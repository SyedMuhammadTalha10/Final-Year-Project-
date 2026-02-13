import sys
import serial
import threading
import time
import statistics
import os
import datetime # Import datetime for report date/time

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QPushButton, QLabel, QVBoxLayout, QHBoxLayout,
    QTabWidget, QMenuBar, QMessageBox, QAction, QStackedWidget, QLineEdit, QTableWidget,
    QTableWidgetItem, QComboBox, QFrame, QSizePolicy, QDialog, QToolBar, QToolButton,
    QInputDialog, QTreeWidget, QTreeWidgetItem, QHeaderView, QFileDialog
)
from PyQt5.QtCore import Qt, pyqtSignal, QObject, QSize, QRect
from PyQt5.QtGui import QIcon, QPixmap, QFont, QPainter, QTextDocument
from PyQt5.QtPrintSupport import QPrinter, QPrintDialog # Import for printing functionality

import pyqtgraph as pg

# For Excel Export
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment

# For PDF Export (WeasyPrint)
try:
    from weasyprint import HTML, CSS
    WEASYPRINT_AVAILABLE = True
except ImportError:
    WEASYPRINT_AVAILABLE = False
    print("WeasyPrint not found. PDF export will be disabled. Please install it: pip install WeasyPrint")


# Custom signal class to safely communicate from the serial reading thread to the GUI thread
class SerialSignal(QObject):
    # Signal emitted when a force reading is received from Arduino
    data_received = pyqtSignal(float, int) # force, steps (which acts as strain)
    
    # Signal emitted when "TEST_END" is received, providing final results from Arduino
    # Arguments: overall_max_force, overall_max_strain, final_force, final_strain
    test_ended = pyqtSignal(float, float, float, float)

class LoginDialog(QDialog):
    """A simple login dialog."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Login")
        self.setFixedSize(300, 150) # Fixed size for the login dialog

        layout = QVBoxLayout()

        # Username input
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Username")
        self.username_input.setFixedHeight(30)
        self.username_input.setStyleSheet("font-size: 14px; padding: 4px;")
        layout.addWidget(QLabel("Username:"))
        layout.addWidget(self.username_input)

        # Password input
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password")
        self.password_input.setEchoMode(QLineEdit.Password) # Mask password input
        self.password_input.setFixedHeight(30)
        self.password_input.setStyleSheet("font-size: 14px; padding: 4px;")
        layout.addWidget(QLabel("Password:"))
        layout.addWidget(self.password_input)

        # Login button
        login_btn = QPushButton("Login")
        login_btn.setFixedHeight(35)
        login_btn.setStyleSheet("font-size: 16px; background-color: #4CAF50; color: white; border-radius: 5px;")
        login_btn.clicked.connect(self.check_login)
        layout.addWidget(login_btn)

        self.setLayout(layout)

    def check_login(self):
        username = self.username_input.text()
        password = self.password_input.text()

        # Basic hardcoded credentials for demonstration
        if username == "admin" and password == "password":
            QMessageBox.information(self, "Login Successful", "Welcome, admin!")
            self.accept() # Close dialog with QDialog.Accepted result
        else:
            QMessageBox.warning(self, "Login Failed", "Invalid username or password.")
            # self.reject() # Don't reject, let user try again. Just show warning.

class TestXpertGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("foodXpert")
        self.setGeometry(100, 100, 1200, 750) # Set initial window size

        self.serial_port = None
        self.try_open_serial()

        # QStackedWidget allows switching between different pages (Home, Main)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # --- Graphing Data Storage ---
        # Stores all completed test graphs: list of {'data': [(strain, force), ...], 'curve': PlotDataItem}
        self.all_graphs_data = [] 
        # Points to the 'data' list of the currently active test in all_graphs_data
        self.current_graph_data = [] 
        # Separate PlotWidget instances for each graph tab
        self.current_test_plot_widget = pg.PlotWidget() # For Execution tab (real-time)
        self.all_tests_plot_widget = pg.PlotWidget() # For Previous Graphs tab (all curves)
        # --- End Graphing Data Storage ---

        self.results = [] # Stores (sample_name, max_force, max_strain, force_end, strain_end) for table display and statistics calculation
        self.test_running = False # Flag to indicate if a test is currently active
        self.logged_in = False # New flag for login status
        self.current_sample_name = "N/A" # To store the name of the sample being tested

        # Initialize the different UI pages
        # Order matters for initialization if widgets depend on each other being created
        self.initWizardTab() 
        self.initExecutionTab()
        self.initPreviousGraphsTab() # NEW: Initialize the previous graphs tab
        self.initResultTab() 
        self.initMainPage() 
        self.initHomePage() 

        # Set the initial page to the Home Page
        self.stack.setCurrentWidget(self.home_page)

        # Initialize the custom signal object for thread-safe GUI updates
        self.serial_signals = SerialSignal()
        self.serial_signals.data_received.connect(self.update_graph)
        self.serial_signals.test_ended.connect(self.handle_test_end)

        # Start the serial reading in a separate thread
        self.read_thread = threading.Thread(target=self.read_serial)
        self.read_thread.daemon = True # Daemon threads exit when the main program exits
        self.read_thread.start()

    def try_open_serial(self):
        """Attempts to open the serial port and provides user feedback."""
        try:
            # Adjust 'COM6' to your Arduino's serial port
            self.serial_port = serial.Serial('COM6', 9600, timeout=1)
            time.sleep(2) # Give Arduino time to reset after serial connection
            QMessageBox.information(self, "Serial Connection", "Successfully connected to COM6.")
        except serial.SerialException as e:
            QMessageBox.critical(self, "Serial Error", f"Could not open COM6:\n{e}\nGUI will still load, but serial communication will be unavailable.")
            self.serial_port = None # Ensure serial_port is None if connection fails

    def initHomePage(self):
        """Initializes the Welcome/Home page of the GUI."""
        self.home_page = QWidget()
        layout = QVBoxLayout()
        
        # --- MODIFIED WELCOME MESSAGES ---
        welcome_label = QLabel("Welcome to Food Texture Testing Machine")
        welcome_label.setAlignment(Qt.AlignCenter)
        welcome_label.setStyleSheet("font-size: 28px; color: #333; font-weight: bold;")

        group_label = QLabel("By Group 43309")
        group_label.setAlignment(Qt.AlignCenter)
        group_label.setStyleSheet("font-size: 18px; color: #555;")

        supervisor_label = QLabel("Supervised By Engr Agha Shakir & Engr Dr Sameer Ahmed")
        supervisor_label.setAlignment(Qt.AlignCenter)
        supervisor_label.setStyleSheet("font-size: 18px; color: #555;")
        # --- END MODIFIED WELCOME MESSAGES ---

        run_btn = QPushButton("Run Test")
        run_btn.setFixedSize(250, 70) # Larger button
        run_btn.setStyleSheet("font-size: 20px; background-color: #4CAF50; color: white; border-radius: 10px;")
        run_btn.clicked.connect(self.showMainPage)

        layout.addWidget(welcome_label)
        layout.addWidget(group_label) # Add new labels
        layout.addWidget(supervisor_label) # Add new labels
        layout.addStretch() # Pushes content to center
        layout.addWidget(run_btn, alignment=Qt.AlignCenter)
        layout.addStretch()
        self.home_page.setLayout(layout)
        self.stack.addWidget(self.home_page)

    def initMainPage(self):
        """Initializes the main application page with tabs and menu bar."""
        self.main_page = QWidget()
        main_layout = QVBoxLayout(self.main_page) # Main layout for the page

        # Create and set up the Menu Bar
        menu_bar = QMenuBar(self)
        self.setMenuBar(menu_bar)
        
        # File Menu
        file_menu = menu_bar.addMenu('FILE')
        # Connect new actions
        new_action = QAction('NEW', self)
        new_action.triggered.connect(self.new_file)
        file_menu.addAction(new_action)

        open_action = QAction('OPEN', self)
        open_action.triggered.connect(self.open_file)
        file_menu.addAction(open_action)

        save_action = QAction('SAVE', self)
        save_action.triggered.connect(self.save_file)
        file_menu.addAction(save_action)

        save_as_action = QAction('SAVE AS', self)
        save_as_action.triggered.connect(self.save_file_as)
        file_menu.addAction(save_as_action)

        quit_action = QAction('QUIT', self)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)
        
        # Print Menu
        print_menu = menu_bar.addMenu('PRINT')
        # Connect Print Actions
        print_result_action = QAction('Print Result', self)
        print_result_action.triggered.connect(self.print_results_dialog)
        print_menu.addAction(print_result_action)

        export_pdf_action = QAction('Export PDF', self)
        export_pdf_action.triggered.connect(self.export_pdf)
        print_menu.addAction(export_pdf_action)

        export_excel_action = QAction('Export Excel', self)
        export_excel_action.triggered.connect(self.export_excel)
        print_menu.addAction(export_excel_action)
        
        # View Menu
        view_menu = menu_bar.addMenu('VIEW')
        # Connect View Action
        view_result_action = QAction('Result', self)
        view_result_action.triggered.connect(self.show_result_tab)
        view_menu.addAction(view_result_action)
        
        # Help Menu
        help_menu = menu_bar.addMenu('HELP')
        # Connect Help Action
        about_machine_action = QAction('About Machine', self)
        about_machine_action.triggered.connect(self.show_about_machine)
        help_menu.addAction(about_machine_action)

        # --- Toolbar Implementation ---
        self.toolbar = QToolBar("Main Toolbar")
        self.addToolBar(Qt.TopToolBarArea, self.toolbar)
        # Increased toolbar height to accommodate icons and text
        self.toolbar.setFixedHeight(100) # Changed from 90 to 100
        self.toolbar.setIconSize(QSize(45, 45)) # Set icon size for buttons
        # Adjusted padding for QToolButton text to give more space
        self.toolbar.setStyleSheet("QToolBar { background-color: #e0e0e0; border-bottom: 1px solid #ccc; }"
                                   "QToolButton { margin: 5px; padding: 8px 10px; border-radius: 5px; font-size: 12pt; }"
                                   "QToolButton:hover { background-color: #d0d0d0; }"
                                   "QToolButton:pressed { background-color: #c0c0c0; }")

        # ----------------------------------------------------------------------
        # NEW CODE ADDED HERE
        # Add a large logo/picture to the far left of the toolbar
        logo_label = QLabel()
        # Load the pixmap and scale it to a bigger size (e.g., 90x90)
        # Make sure 'icons/logo.png' exists in your project directory
        logo_pixmap = QPixmap("icons/logo.png") 
        if not logo_pixmap.isNull():
            logo_label.setPixmap(logo_pixmap.scaled(QSize(90, 90), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.toolbar.addWidget(logo_label)
        
        self.toolbar.addSeparator() # Separator after the logo
        # END NEW CODE
        # ----------------------------------------------------------------------

        # Create QToolButton directly for better control over text appearance
        self.send_tool_btn = QToolButton(self)
        self.send_tool_btn.setText("Send Inputs")
        self.send_tool_btn.setIcon(QIcon(QPixmap("icons/send.png")))
        self.send_tool_btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.send_tool_btn.clicked.connect(self.send_inputs)
        self.toolbar.addWidget(self.send_tool_btn)

        self.start_tool_btn = QToolButton(self)
        self.start_tool_btn.setText("Start Test")
        self.start_tool_btn.setIcon(QIcon(QPixmap("icons/start.png")))
        self.start_tool_btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.start_tool_btn.clicked.connect(self.start_test)
        self.toolbar.addWidget(self.start_tool_btn)

        self.reset_tool_btn = QToolButton(self)
        self.reset_tool_btn.setText("Reset All")
        self.reset_tool_btn.setIcon(QIcon(QPixmap("icons/reset.png")))
        self.reset_tool_btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.reset_tool_btn.clicked.connect(self.reset_all)
        self.toolbar.addWidget(self.reset_tool_btn)
        
        # Add a separator to push the next buttons to the right
        self.toolbar.addSeparator() 
        
        # Spacer widget for right alignment (a bit of a hack for QToolBar)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.toolbar.addWidget(spacer)

        self.login_tool_btn = QToolButton(self)
        self.login_tool_btn.setText("Login")
        self.login_tool_btn.setIcon(QIcon(QPixmap("icons/user.png")))
        self.login_tool_btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.login_tool_btn.clicked.connect(self.show_login_dialog)
        self.toolbar.addWidget(self.login_tool_btn)

        self.logout_tool_btn = QToolButton(self)
        self.logout_tool_btn.setText("Logout")
        self.logout_tool_btn.setIcon(QIcon(QPixmap("icons/logout.png")))
        self.logout_tool_btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.logout_tool_btn.clicked.connect(self.logout)
        self.logout_tool_btn.setVisible(False) # Initially hidden
        self.toolbar.addWidget(self.logout_tool_btn)

        # Create Tab Widget (moved to be under toolbar in the main_layout)
        self.tabs = QTabWidget()
        # initWizardTab, initExecutionTab, initResultTab are called in __init__ now
        self.tabs.addTab(self.wizard_tab, "Wizard")
        self.tabs.addTab(self.execution_tab, "Execution")
        self.tabs.addTab(self.previous_graphs_tab, "Previous Graphs") # NEW: Add the new tab here
        self.tabs.addTab(self.result_tab, "Result") # Add the new Result tab

        main_layout.addWidget(self.tabs) # Add tabs to the main layout
        self.main_page.setLayout(main_layout) # Set the layout for main_page
        self.stack.addWidget(self.main_page)

    def initWizardTab(self):
        """Initializes the 'Wizard' tab for test configuration with larger inputs and buttons."""
        layout = QVBoxLayout()
        layout.setSpacing(15) # Increase vertical spacing between widgets

        # Helper function to create a labeled input row with increased sizes
        def add_input_row(label_text, line_edit_widget):
            row = QHBoxLayout()
            label = QLabel(label_text)
            label.setMinimumWidth(250) # Increased minimum width for labels
            label.setStyleSheet("font-size: 18px; font-weight: bold;") # Larger font for labels

            line_edit_widget.setMinimumWidth(200) # Increased minimum width for input fields
            line_edit_widget.setFixedHeight(40) # Set a fixed height for input fields
            line_edit_widget.setStyleSheet("font-size: 16px; padding: 5px; border: 1px solid #ccc; border-radius: 5px;")
            
            row.addWidget(label)
            row.addWidget(line_edit_widget)
            row.addStretch() # Pushes widgets to the left, distributing space
            return row

        # Test Selector Row - Made larger
        test_selector_row = QHBoxLayout()
        test_selector_label = QLabel("Select Test Type:")
        test_selector_label.setMinimumWidth(250)
        test_selector_label.setStyleSheet("font-size: 18px; font-weight: bold;")
        
        self.test_selector = QComboBox()
        self.test_selector.addItems(["Select Test", "Tensile Test", "Compression Test"])
        self.test_selector.setMinimumWidth(250) # Larger width for the combo box
        self.test_selector.setFixedHeight(40) # Larger height
        self.test_selector.setStyleSheet("font-size: 16px; padding: 5px; border: 1px solid #ccc; border-radius: 5px;")
        self.test_selector.currentIndexChanged.connect(self.test_selected)
        
        test_selector_row.addWidget(test_selector_label)
        test_selector_row.addWidget(self.test_selector)
        test_selector_row.addStretch()

        # Input fields - Now using the customized add_input_row
        self.pre_speed_input = QLineEdit()
        self.test_speed_input = QLineEdit()
        self.return_speed_input = QLineEdit()
        self.threshold_input = QLineEdit()
        self.length_input = QLineEdit()

        # Add all rows to the main layout
        layout.addLayout(test_selector_row)
        layout.addLayout(add_input_row("Pre-Load Speed (mm/min):", self.pre_speed_input))
        layout.addLayout(add_input_row("Test Speed (mm/min):", self.test_speed_input))
        layout.addLayout(add_input_row("Return Speed (mm/min):", self.return_speed_input))
        layout.addLayout(add_input_row("Start Force Threshold (N):", self.threshold_input))
        layout.addLayout(add_input_row("Original Sample Length (mm):", self.length_input))
        
        layout.addStretch(1) 
        layout.addStretch(2)

        self.wizard_tab = QWidget()
        self.wizard_tab.setLayout(layout)

    def initExecutionTab(self):
        """Initializes the 'Execution' tab for live graph, series test tree, and result/statistics tables."""
        main_layout = QHBoxLayout()

        # Left Column: Series Test Tree
        left_column_layout = QVBoxLayout()
        left_column_layout.addWidget(QLabel("<h2>Series Tests</h2>"))

        self.series_test_tree = QTreeWidget()
        self.series_test_tree.setHeaderLabels(["Sample Name"])
        self.series_test_tree.header().setSectionResizeMode(QHeaderView.Stretch) # Make header stretch
        self.series_test_tree.setMinimumWidth(200) # Give it some fixed width
        left_column_layout.addWidget(self.series_test_tree)
        left_column_layout.addStretch(1) # Push content to top

        # Middle Column: Graph (Real-time for current test)
        graph_layout = QVBoxLayout()
        self.graph_curve = self.current_test_plot_widget.plot([], [], pen=pg.mkPen('b', width=2))
        self.current_test_plot_widget.setLabel('left', 'Force (N)')
        self.current_test_plot_widget.setLabel('bottom', 'Strain (mm)')
        self.current_test_plot_widget.setTitle("Real-time Force vs. Strain Curve (Current Test)")
        self.current_test_plot_widget.setBackground('w') # White background for graph
        self.current_test_plot_widget.addLegend() # Add legend if multiple curves are planned

        graph_layout.addWidget(self.current_test_plot_widget) # Use current_test_plot_widget here
        graph_layout.addStretch(1) # Push content to top

        # Right Column: Results Table, Statistics Table, Specimen Dimensions
        right_column_layout = QVBoxLayout()

        # Test Results Table (Duplicate for Execution Tab)
        right_column_layout.addWidget(QLabel("<h2>Test Results</h2>"))
        self.exec_results_table = QTableWidget(0, 5) # New instance for Execution tab
        self.exec_results_table.setHorizontalHeaderLabels(["Sample Name", "Max Force (N)", "Max Strain (mm)", "Force End (N)", "Strain End (mm)"])
        self.exec_results_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.exec_results_table.horizontalHeader().setStretchLastSection(True)
        right_column_layout.addWidget(self.exec_results_table)

        # Statistics Table (Duplicate for Execution Tab)
        right_column_layout.addWidget(QLabel("<h2>Statistics</h2>"))
        self.exec_stats_table = QTableWidget(3, 4) # New instance for Execution tab
        self.exec_stats_table.setVerticalHeaderLabels(["Average", "Standard Deviation", "Variation (CV%)"])
        self.exec_stats_table.setHorizontalHeaderLabels(["Max Force (N)", "Max Strain (mm)", "Force End (N)", "Strain End (mm)"])
        self.exec_stats_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.exec_stats_table.horizontalHeader().setStretchLastSection(True)
        right_column_layout.addWidget(self.exec_stats_table)

        # Specimen Dimensions Input
        specimen_layout = QHBoxLayout()
        
        label_thick = QLabel("Thickness (mm):")
        self.thickness_input = QLineEdit()
        self.thickness_input.setFixedWidth(80)
        self.thickness_input.setStyleSheet("padding: 5px; border: 1px solid #ccc; border-radius: 4px;")

        label_width = QLabel("Width (mm):")
        self.width_input = QLineEdit()
        self.width_input.setFixedWidth(80)
        self.width_input.setStyleSheet("padding: 5px; border: 1px solid #ccc; border-radius: 4px;")

        specimen_layout.addWidget(label_thick)
        specimen_layout.addWidget(self.thickness_input)
        specimen_layout.addWidget(label_width)
        specimen_layout.addWidget(self.width_input)
        specimen_layout.addStretch()

        right_column_layout.addWidget(QLabel("Current Specimen Dimensions (for calculation):"))
        right_column_layout.addLayout(specimen_layout)
        right_column_layout.addStretch() # Add stretch to push content to top

        # Add the three columns to the main layout
        main_layout.addLayout(left_column_layout, 1) # Tree takes 1 part of space
        main_layout.addLayout(graph_layout, 3) # Graph takes 3 parts of space
        main_layout.addLayout(right_column_layout, 2) # Right panel takes 2 parts of space

        self.execution_tab = QWidget()
        self.execution_tab.setLayout(main_layout)

    def initPreviousGraphsTab(self):
        """Initializes the 'Previous Graphs' tab to display all test plots."""
        layout = QVBoxLayout()
        
        self.all_tests_plot_widget.setLabel('left', 'Force (N)')
        self.all_tests_plot_widget.setLabel('bottom', 'Strain (mm)')
        self.all_tests_plot_widget.setTitle("All Force vs. Strain Curves (Historical Data)")
        self.all_tests_plot_widget.setBackground('w') # White background
        self.all_tests_plot_widget.addLegend() # Add legend for multiple curves
        
        layout.addWidget(self.all_tests_plot_widget)
        
        self.previous_graphs_tab = QWidget()
        self.previous_graphs_tab.setLayout(layout)

    def initResultTab(self):
        """Initializes the new 'Result' tab with two groups: Result Table and Statistics Table."""
        layout = QVBoxLayout()
        layout.setSpacing(20) # Add spacing between groups

        # Group 1: Test Result Table
        results_group_box = QFrame()
        results_group_box.setFrameShape(QFrame.StyledPanel)
        results_group_box.setFrameShadow(QFrame.Raised)
        results_group_layout = QVBoxLayout(results_group_box)
        results_group_layout.addWidget(QLabel("<h2>Test Results</h2>")) # Larger title
        
        # This is the original results_table instance, used also on the Result tab
        self.result_tab_results_table = QTableWidget(0, 5) 
        self.result_tab_results_table.setHorizontalHeaderLabels(["Sample Name", "Max Force (N)", "Max Strain (mm)", "Force End (N)", "Strain End (mm)"])
        self.result_tab_results_table.setEditTriggers(QTableWidget.NoEditTriggers) # Make table read-only
        self.result_tab_results_table.horizontalHeader().setStretchLastSection(True) # Last column takes available space
        results_group_layout.addWidget(self.result_tab_results_table)

        # Group 2: Statistics Table
        stats_group_box = QFrame()
        stats_group_box.setFrameShape(QFrame.StyledPanel)
        stats_group_box.setFrameShadow(QFrame.Raised)
        stats_group_layout = QVBoxLayout(stats_group_box)
        stats_group_layout.addWidget(QLabel("<h2>Statistics</h2>")) # Larger title
        
        # This is the original stats_table instance, used also on the Result tab
        self.result_tab_stats_table = QTableWidget(3, 4) 
        self.result_tab_stats_table.setVerticalHeaderLabels(["Average", "Standard Deviation", "Variation (CV%)"]) # Changed to CV%
        self.result_tab_stats_table.setHorizontalHeaderLabels(["Max Force (N)", "Max Strain (mm)", "Force End (N)", "Strain End (mm)"])
        self.result_tab_stats_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.result_tab_stats_table.horizontalHeader().setStretchLastSection(True)
        stats_group_layout.addWidget(self.result_tab_stats_table)

        layout.addWidget(results_group_box)
        layout.addWidget(stats_group_box)
        layout.addStretch() # Push content to top

        self.result_tab = QWidget()
        self.result_tab.setLayout(layout)

    # --- NEW FILE MENU METHODS ---
    def new_file(self):
        """Handles the 'New' action: prompts to save, then resets all data."""
        reply = QMessageBox.question(self, 'New Test',
                                     "Do you want to clear all current data and start a new test?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.reset_all() # Reuse existing reset logic
            QMessageBox.information(self, "New Test", "New test environment prepared.")

    def open_file(self):
        """Handles the 'Open' action: opens a folder dialog and then opens the selected folder."""
        # Get the directory of the current script
        script_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Open a file dialog to select a directory
        directory = QFileDialog.getExistingDirectory(self, "Open Folder", script_dir)

        if directory:
            try:
                # Open the selected directory using the default file explorer
                # This is OS-specific. For Windows, os.startfile is appropriate.
                # For macOS: os.system(f'open "{directory}"')
                # For Linux: os.system(f'xdg-open "{directory}"')
                os.startfile(directory) 
                QMessageBox.information(self, "Open Folder", f"Opened folder:\n{directory}")
            except Exception as e:
                QMessageBox.critical(self, "Error Opening Folder", f"Could not open folder:\n{e}")
        else:
            QMessageBox.information(self, "Open Folder", "No folder selected.")

    def save_file(self):
        """Handles the 'Save' action: prompts for a file name and pretends to save."""
        # Get the directory of the current script
        script_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Open a save file dialog, defaulting to the script's directory
        # For a real app, you'd add filters like "Text Files (*.txt);;All Files (*)"
        file_path, _ = QFileDialog.getSaveFileName(self, "Save File", script_dir, "All Files (*);;Test Data (*.txt)")

        if file_path:
            # In a real application, you would write your data (self.results, graph_data, etc.) to file_path
            QMessageBox.information(self, "Save File", f"Simulating save to:\n{file_path}\n(Actual data not saved yet)")
        else:
            QMessageBox.information(self, "Save File", "Save cancelled.")

    def save_file_as(self):
        """Handles the 'Save As' action: always prompts for a new file name and pretends to save."""
        # This is essentially the same as save_file for now, as no actual data saving logic is implemented.
        self.save_file() # Reuse the save_file dialog logic
        QMessageBox.information(self, "Save As File", "Save As dialog shown.\n(Actual data not saved yet)")
    # --- END NEW FILE METHODS ---

    # --- PRINT MENU METHODS ---
    def print_results_dialog(self):
        """Opens a print dialog to print the content of the results and statistics tables."""
        printer = QPrinter()
        print_dialog = QPrintDialog(printer, self)
        if print_dialog.exec_() == QDialog.Accepted:
            painter = QPainter(printer)
            font = QFont("Arial", 10)
            painter.setFont(font)
            y_offset = 50

            # Title
            painter.drawText(50, y_offset, "Test Results Report")
            y_offset += 50

            # Print Test Results Table
            painter.drawText(50, y_offset, "Test Results:")
            y_offset += 30
            # Get table content as HTML for easier printing (or draw cell by cell)
            html = "<html><body>"
            html += "<h3>Test Results</h3>"
            html += "<table border='1' cellpadding='5' cellspacing='0' style='width:100%;'>"
            html += "<tr>"
            for col in range(self.result_tab_results_table.columnCount()):
                html += f"<th>{self.result_tab_results_table.horizontalHeaderItem(col).text()}</th>"
            html += "</tr>"
            for row in range(self.result_tab_results_table.rowCount()):
                html += "<tr>"
                for col in range(self.result_tab_results_table.columnCount()):
                    item = self.result_tab_results_table.item(row, col)
                    html += f"<td>{item.text() if item else ''}</td>"
                html += "</tr>"
            html += "</table>"
            
            # Print Statistics Table
            html += "<h3>Statistics</h3>"
            html += "<table border='1' cellpadding='5' cellspacing='0' style='width:100%;'>"
            # Headers
            html += "<tr><th></th>" # Empty cell for vertical headers
            for col in range(self.result_tab_stats_table.columnCount()):
                html += f"<th>{self.result_tab_stats_table.horizontalHeaderItem(col).text()}</th>"
            html += "</tr>"
            # Data rows
            for row in range(self.result_tab_stats_table.rowCount()):
                html += f"<tr><td>{self.result_tab_stats_table.verticalHeaderItem(row).text()}</td>"
                for col in range(self.result_tab_stats_table.columnCount()):
                    item = self.result_tab_stats_table.item(row, col)
                    html += f"<td>{item.text() if item else ''}</td>"
                html += "</tr>"
            html += "</table>"
            html += "</body></html>"

            doc = QTextDocument()
            doc.setHtml(html)
            doc.setTextWidth(printer.pageRect().width() - 100) # Set text width to fit page
            doc.drawContents(painter, QRect(50, y_offset, painter.device().width() - 100, painter.device().height() - y_offset))
            
            painter.end()
            QMessageBox.information(self, "Print Status", "Printing initiated for results.")


    def export_pdf(self):
        """Exports all relevant test data, graph, and settings to a PDF file."""
        file_path, _ = QFileDialog.getSaveFileName(self, "Export PDF", "", "PDF Files (*.pdf)")
        if not file_path:
            return

        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(file_path)

        painter = QPainter(printer)
        page_rect = printer.pageRect()
        margin = 50 # Pixels from page edge

        current_y = margin
        line_height = painter.fontMetrics().height() + 5

        def draw_text_with_wrap(text, rect, flags=Qt.AlignLeft | Qt.AlignTop):
            nonlocal current_y
            text_rect = painter.drawText(rect, flags, text)
            current_y = text_rect.bottom() + line_height / 2 # Update Y based on actual drawn text height

        try:
            # --- Page 1: Report Title and Wizard Options ---
            painter.setFont(QFont("Arial", 24, QFont.Bold))
            painter.drawText(margin, current_y, "Food Texture Testing Report")
            current_y += 2 * line_height

            painter.setFont(QFont("Arial", 16, QFont.Bold))
            painter.drawText(margin, current_y, f"Report Date: {time.strftime('%Y-%m-%d %H:%M:%S')}")
            current_y += line_height

            if self.current_sample_name != "N/A":
                painter.drawText(margin, current_y, f"Last Sample Tested: {self.current_sample_name}")
            else:
                painter.drawText(margin, current_y, "No specific sample tested in this report.")
            current_y += 2 * line_height

            painter.setFont(QFont("Arial", 18, QFont.Bold))
            painter.drawText(margin, current_y, "1. Wizard Options")
            current_y += line_height

            painter.setFont(QFont("Arial", 12))
            wizard_data = [
                ("Test Type:", self.test_selector.currentText()),
                ("Pre-Load Speed (mm/min):", self.pre_speed_input.text()),
                ("Test Speed (mm/min):", self.test_speed_input.text()),
                ("Return Speed (mm/min):", self.return_speed_input.text()),
                ("Start Force Threshold (N):", self.threshold_input.text()),
                ("Original Sample Length (mm):", self.length_input.text()),
            ]

            # Draw wizard data in a simple table-like format
            col1_width = 300 # Width for labels
            col2_width = 200 # Width for values
            for label, value in wizard_data:
                if current_y + line_height > page_rect.height() - margin:
                    printer.newPage()
                    current_y = margin
                painter.drawText(margin, current_y, col1_width, line_height, Qt.AlignLeft, label)
                painter.drawText(margin + col1_width + 20, current_y, col2_width, line_height, Qt.AlignLeft, str(value))
                current_y += line_height
            current_y += 2 * line_height # Add extra space after wizard options

            # --- Graph Snapshot (All Historical Graphs) ---
            painter.setFont(QFont("Arial", 18, QFont.Bold))
            painter.drawText(margin, current_y, "2. All Force vs. Strain Graphs (Historical)")
            current_y += line_height

            if self.all_graphs_data:
                # Capture the all_tests_plot_widget as a QPixmap
                graph_pixmap = self.all_tests_plot_widget.grab() 
                
                # Calculate ideal size maintaining aspect ratio
                max_graph_width = page_rect.width() - 2 * margin
                max_graph_height = page_rect.height() - current_y - margin # Remaining space on page

                scaled_pixmap = graph_pixmap.scaled(max_graph_width, max_graph_height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                
                # Check if new page is needed for graph
                if current_y + scaled_pixmap.height() + line_height > page_rect.height() - margin:
                    printer.newPage()
                    current_y = margin

                painter.drawPixmap(margin, current_y, scaled_pixmap)
                current_y += scaled_pixmap.height() + 2 * line_height
            else:
                painter.setFont(QFont("Arial", 12, QFont.Italic))
                painter.drawText(margin, current_y, "No historical graph data available.")
                current_y += line_height
            
            # --- New Page for Tables if needed ---
            if current_y + (self.result_tab_results_table.rowCount() + 2) * line_height + (self.result_tab_stats_table.rowCount() + 2) * line_height > page_rect.height() - margin:
                printer.newPage()
                current_y = margin

            # --- Test Results Table ---
            painter.setFont(QFont("Arial", 18, QFont.Bold))
            painter.drawText(margin, current_y, "3. Test Results Table")
            current_y += line_height

            painter.setFont(QFont("Arial", 10)) # Smaller font for table content
            html_table_results = "<table border='1' cellpadding='5' cellspacing='0' style='width:100%; border-collapse: collapse;'>"
            html_table_results += "<tr>"
            for col in range(self.result_tab_results_table.columnCount()):
                html_table_results += f"<th>{self.result_tab_results_table.horizontalHeaderItem(col).text()}</th>"
            html_table_results += "</tr>"
            for row in range(self.result_tab_results_table.rowCount()):
                html_table_results += "<tr>"
                for col in range(self.result_tab_results_table.columnCount()):
                    item = self.result_tab_results_table.item(row, col)
                    html_table_results += f"<td>{item.text() if item else ''}</td>"
                html_table_results += "</tr>"
            html_table_results += "</table>"
            
            doc_results = QTextDocument()
            doc_results.setHtml(html_table_results)
            doc_results.setTextWidth(page_rect.width() - 2 * margin) # Ensure table fits horizontally
            
            # Draw results table
            if current_y + doc_results.size().height() > page_rect.height() - margin:
                 printer.newPage()
                 current_y = margin
            painter.save() # Save painter state
            painter.translate(margin, current_y) # Move origin for drawing
            doc_results.drawContents(painter)
            painter.restore() # Restore painter state
            current_y += doc_results.size().height() + 2 * line_height

            # --- Statistics Table ---
            painter.setFont(QFont("Arial", 18, QFont.Bold))
            painter.drawText(margin, current_y, "4. Statistics Table")
            current_y += line_height

            painter.setFont(QFont("Arial", 10)) # Smaller font for table content
            html_table_stats = "<table border='1' cellpadding='5' cellspacing='0' style='width:100%; border-collapse: collapse;'>"
            html_table_stats += "<tr><th></th>"
            for col in range(self.result_tab_stats_table.columnCount()):
                html_table_stats += f"<th>{self.result_tab_stats_table.horizontalHeaderItem(col).text()}</th>"
            html_table_stats += "</tr>"
            for row in range(self.result_tab_stats_table.rowCount()):
                html_table_stats += f"<tr><td>{self.result_tab_stats_table.verticalHeaderItem(row).text()}</td>"
                for col in range(self.result_tab_stats_table.columnCount()):
                    item = self.result_tab_stats_table.item(row, col)
                    html_table_stats += f"<td>{item.text() if item else ''}</td>"
                html_table_stats += "</tr>"
            html_table_stats += "</table>"

            doc_stats = QTextDocument()
            doc_stats.setHtml(html_table_stats)
            doc_stats.setTextWidth(page_rect.width() - 2 * margin) # Ensure table fits horizontally

            # Draw stats table
            if current_y + doc_stats.size().height() > page_rect.height() - margin:
                 printer.newPage()
                 current_y = margin
            painter.save()
            painter.translate(margin, current_y)
            doc_stats.drawContents(painter)
            painter.restore()
            current_y += doc_stats.size().height() + 2 * line_height

            painter.end()
            QMessageBox.information(self, "Export PDF", f"PDF exported successfully to:\n{file_path}")

        except Exception as e:
            QMessageBox.critical(self, "Export PDF Error", f"Failed to export PDF: {e}")

    def export_excel(self):
        """Exports test data and statistics to an Excel file."""
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Excel", "", "Excel Files (*.xlsx)")
        if not file_path:
            return

        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Test Report"

            # --- Wizard Options ---
            ws.append(["Food Texture Testing Report"])
            ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=4)
            ws["A1"].font = Font(bold=True, size=16)
            ws["A1"].alignment = Alignment(horizontal='center')
            ws.append([]) # Spacer row
            
            ws.append(["Wizard Options"])
            ws.append(["Test Type:", self.test_selector.currentText()])
            ws.append(["Pre-Load Speed (mm/min):", self.pre_speed_input.text()])
            ws.append(["Test Speed (mm/min):", self.test_speed_input.text()])
            ws.append(["Return Speed (mm/min):", self.return_speed_input.text()])
            ws.append(["Start Force Threshold (N):", self.threshold_input.text()])
            ws.append(["Original Sample Length (mm):", self.length_input.text()])
            ws.append([]) # Spacer row
            ws.append([]) # Spacer row

            # --- Test Results Table ---
            ws.append(["Test Results"])
            ws.append([self.result_tab_results_table.horizontalHeaderItem(col).text() for col in range(self.result_tab_results_table.columnCount())])
            for row_data in self.results:
                ws.append(list(row_data)) # Append the tuple directly

            ws.append([]) # Spacer row
            ws.append([]) # Spacer row

            # --- Statistics Table ---
            ws.append(["Statistics"])
            stats_headers = [""] + [self.result_tab_stats_table.horizontalHeaderItem(col).text() for col in range(self.result_tab_stats_table.columnCount())]
            ws.append(stats_headers)

            for row_idx in range(self.result_tab_stats_table.rowCount()):
                row_data = [self.result_tab_stats_table.verticalHeaderItem(row_idx).text()]
                for col_idx in range(self.result_tab_stats_table.columnCount()):
                    item = self.result_tab_stats_table.item(row_idx, col_idx)
                    row_data.append(item.text() if item else "")
                ws.append(row_data)

            # Auto-size columns (optional, but good for readability)
            for column in ws.columns:
                max_length = 0
                column_letter = column[0].column_letter # Get the column letter (e.g., 'A')
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                adjusted_width = (max_length + 2)
                ws.column_dimensions[column_letter].width = adjusted_width

            wb.save(file_path)
            QMessageBox.information(self, "Export Excel", f"Data exported successfully to:\n{file_path}")

        except Exception as e:
            QMessageBox.critical(self, "Export Excel Error", f"Failed to export Excel: {e}")

    # --- END PRINT MENU METHODS ---

    # --- VIEW MENU METHODS ---
    def show_result_tab(self):
        """Switches the current tab to the 'Result' tab."""
        self.tabs.setCurrentWidget(self.result_tab)
        QMessageBox.information(self, "Navigation", "Navigated to the Result Tab.")
    # --- END VIEW MENU METHODS ---

    # --- HELP MENU METHODS ---
    def show_about_machine(self):
        """Displays an 'About Machine' information box."""
        about_text = (
            "Food Texture Testing machine designed by Group 43309 and supervised by Engr Agha Shakir & Engr Dr Sameer Ahmed.\n\n"
            "This machine is a versatile instrument capable of performing various texture analysis tests "
            "on food samples. It primarily supports **Tensile** and **Compression** testing modes. "
            "Users can define critical parameters such as pre-load speed, test speed, return speed, "
            "and a force threshold for initiating tests. The machine precisely measures force and "
            "strain, providing real-time data visualization and detailed statistical analysis, "
            "essential for quality control and research in food science."
        )
        
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("About Food Texture Testing Machine")
        msg_box.setIcon(QMessageBox.Information)
        msg_box.setTextFormat(Qt.RichText) # Allows for basic HTML-like formatting if needed, though not used here
        msg_box.setText(f"<b>Food Texture Testing Machine</b><br><br>{about_text}")
        msg_box.setStandardButtons(QMessageBox.Ok)
        
        # Set a fixed size for the message box to ensure readability and consistent appearance
        # You might need to adjust these values based on font rendering on different OS/screens
        msg_box.setFixedSize(500, 300) 
        
        msg_box.exec_()
    # --- END HELP MENU METHODS ---

    def test_selected(self):
        """Sends the selected test mode ('t' for Tensile, 's' for Compression) to Arduino."""
        if not self.serial_port or not self.serial_port.is_open:
            QMessageBox.warning(self, "Serial Error", "Serial port not available. Cannot select test mode.")
            return

        mode = self.test_selector.currentText()
        if mode == "Tensile Test":
            self.serial_port.write(b't')
            QMessageBox.information(self, "Test Mode", "Tensile Test mode selected on Arduino.")
        elif mode == "Compression Test":
            self.serial_port.write(b's')
            QMessageBox.information(self, "Test Mode", "Compression Test mode selected on Arduino.")
        else:
            # If "Select Test" is chosen, clear previous mode or do nothing
            pass

    def send_inputs(self):
        """Sends all configured test parameters to the Arduino.
           This method is connected to the 'Send Inputs' toolbar button.
        """
        if not self.logged_in:
            QMessageBox.warning(self, "Access Denied", "Please login to perform this action.")
            return

        if not self.serial_port or not self.serial_port.is_open:
            QMessageBox.warning(self, "Serial Error", "Serial port not available. Cannot send inputs.")
            return
        try:
            pre_speed = float(self.pre_speed_input.text())
            test_speed = float(self.test_speed_input.text())
            return_speed = float(self.return_speed_input.text())
            threshold = float(self.threshold_input.text())
            original_length = float(self.length_input.text()) # Get original length from input

            # Validate inputs
            if not all(isinstance(val, (int, float)) for val in [pre_speed, test_speed, return_speed, threshold, original_length]):
                raise ValueError("All inputs must be valid numbers.")

        except ValueError:
            QMessageBox.warning(self, "Input Error", "Please enter valid numbers for all parameters (speeds, threshold, original length).")
            return
        except Exception as e:
            QMessageBox.critical(self, "Error", f"An unexpected error occurred while reading inputs: {e}")
            return

        try:
            # Send values one by one, with a small delay for Arduino processing
            self.serial_port.write(f"{pre_speed}\n".encode())
            time.sleep(0.1)
            self.serial_port.write(f"{test_speed}\n".encode())
            time.sleep(0.1)
            self.serial_port.write(f"{return_speed}\n".encode())
            time.sleep(0.1)
            self.serial_port.write(f"{threshold}\n".encode())
            time.sleep(0.1)
            self.serial_port.write(f"{original_length}\n".encode()) # Send original length
            time.sleep(0.1)

            QMessageBox.information(self, "Inputs Sent", "All test parameters sent to Arduino successfully.")
        except serial.SerialException as e:
            QMessageBox.critical(self, "Serial Communication Error", f"Failed to send data to Arduino: {e}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"An unexpected error occurred during input transmission: {e}")


    def start_test(self):
        """Initiates the test sequence on the Arduino and prepares the GUI for data acquisition.
           This method is connected to the 'Start Test' toolbar button.
        """
        if not self.logged_in:
            QMessageBox.warning(self, "Access Denied", "Please login to perform this action.")
            return

        if not self.serial_port or not self.serial_port.is_open:
            QMessageBox.warning(self, "Serial Error", "Serial port not available. Cannot start test.")
            return

        if self.test_running:
            QMessageBox.information(self, "Test Status", "A test is already running.")
            return
            
        # Clear the real-time graph and its data for the new test
        self.current_graph_data = [] # Reset for the new test
        self.current_test_plot_widget.clear() # Clear the plot
        # Re-create the plot curve item to ensure it's visible and new
        self.graph_curve = self.current_test_plot_widget.plot([], [], pen=pg.mkPen('b', width=2))
        
        # Add a new entry to all_graphs_data and associate a new curve with it
        pen_styles = [pg.mkPen('b', width=2), pg.mkPen('g', width=2), pg.mkPen('r', width=2), pg.mkPen('c', width=2), pg.mkPen('m', width=2)]
        new_curve_index = len(self.all_graphs_data)
        pen = pen_styles[new_curve_index % len(pen_styles)]
        
        # Create a new PlotDataItem on the all_tests_plot_widget
        new_curve_item = self.all_tests_plot_widget.plot([], [], pen=pen, name=f"Test {new_curve_index + 1}")
        
        # Store the reference to the data list and the curve item
        self.all_graphs_data.append({'data': self.current_graph_data, 'curve': new_curve_item})
        
        # Prompt for sample name
        sample_name, ok = QInputDialog.getText(self, "Sample Name", "Enter sample name for this test:")
        if not ok or not sample_name:
            QMessageBox.warning(self, "Input Required", "Sample name is required to start the test.")
            # Clean up the newly added empty curve if the user cancels
            if self.all_graphs_data and self.all_graphs_data[-1]['data'] == self.current_graph_data:
                self.all_tests_plot_widget.removeItem(self.all_graphs_data[-1]['curve'])
                self.all_graphs_data.pop()
            return

        self.current_sample_name = sample_name

        try:
            self.serial_port.write(b'1') # Send '1' to Arduino to start the test
            self.test_running = True
            QMessageBox.information(self, "Test Status", f"Test started for sample '{self.current_sample_name}'. Receiving data...")
            self.tabs.setCurrentWidget(self.execution_tab) # Switch to execution tab automatically
        except serial.SerialException as e:
            QMessageBox.critical(self, "Serial Communication Error", f"Failed to send start command to Arduino: {e}")
            self.test_running = False # Ensure flag is reset if command fails
            # Clean up the newly added empty curve if serial command fails
            if self.all_graphs_data and self.all_graphs_data[-1]['data'] == self.current_graph_data:
                self.all_tests_plot_widget.removeItem(self.all_graphs_data[-1]['curve'])
                self.all_graphs_data.pop()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"An unexpected error occurred while starting test: {e}")
            self.test_running = False
            # Clean up the newly added empty curve if other error occurs
            if self.all_graphs_data and self.all_graphs_data[-1]['data'] == self.current_graph_data:
                self.all_tests_plot_widget.removeItem(self.all_graphs_data[-1]['curve'])
                self.all_graphs_data.pop()


    def reset_all(self):
        """Resets all GUI inputs, data, graphs, and tables to their initial state.
           This is the method to use when you want to clear *all* previous test data.
           This method is connected to the 'Reset All' toolbar button.
        """
        if not self.logged_in:
            QMessageBox.warning(self, "Access Denied", "Please login to perform this action.")
            return
            
        # Reset Wizard tab inputs
        self.test_selector.setCurrentIndex(0)
        self.pre_speed_input.clear()
        self.test_speed_input.clear()
        self.return_speed_input.clear()
        self.threshold_input.clear()
        self.length_input.clear()

        # Reset Specimen dimensions (if used for GUI calculations only)
        self.thickness_input.clear()
        self.width_input.clear()

        # Clear all graph data and curves from both plot widgets
        self.all_graphs_data.clear()
        self.current_graph_data.clear() # Ensure this is also cleared
        
        # Clear the real-time plot and then re-add the curve item
        self.current_test_plot_widget.clear()
        self.graph_curve = self.current_test_plot_widget.plot([], [], pen=pg.mkPen('b', width=2))
        
        # Clear historical plot
        self.all_tests_plot_widget.clear()

        # Clear results table and internal results list (for multiple tests)
        # Clear both table instances
        self.exec_results_table.setRowCount(0)
        self.result_tab_results_table.setRowCount(0)
        self.results.clear() # Clear internal results list for statistics

        # Clear statistics table (both instances)
        for table in [self.exec_stats_table, self.result_tab_stats_table]:
            for row in range(table.rowCount()):
                for col in range(table.columnCount()):
                    table.setItem(row, col, QTableWidgetItem(""))

        # Clear series test tree
        self.series_test_tree.clear()
            
        self.test_running = False # Ensure testRunning flag is false
        self.current_sample_name = "N/A" # Reset current sample name
        QMessageBox.information(self, "Reset", "All GUI data and inputs have been reset.")
        # Optionally send a reset command to Arduino if you have one (e.g., self.serial_port.write(b'r'))


    def read_serial(self):
        """
        Thread function to continuously read data from the serial port.
        Emits signals to update the GUI safely.
        """
        steps = 0
        arduino_max_force_val = 0.0
        arduino_max_strain_val = 0.0
        arduino_final_force_val = 0.0
        arduino_final_strain_val = 0.0

        while True:
            if self.serial_port and self.serial_port.is_open and self.serial_port.in_waiting:
                try:
                    line = self.serial_port.readline().decode().strip()
                    # print(f"Received: {line}") # Debugging: print all incoming lines

                    if line == "TEST_END":
                        print("TEST_END signal received from Arduino.")
                        self.serial_signals.test_ended.emit(
                            arduino_max_force_val,
                            arduino_max_strain_val,
                            arduino_final_force_val,
                            arduino_final_strain_val
                        )
                        self.test_running = False # Stop further graph updates
                        # Reset Arduino-specific collected values for the next test
                        arduino_max_force_val = 0.0
                        arduino_max_strain_val = 0.0
                        arduino_final_force_val = 0.0
                        arduino_final_strain_val = 0.0
                        steps = 0 # Reset steps for the next test
                        continue

                    elif line.startswith("MAX_FORCE:"):
                        try:
                            arduino_max_force_val = float(line.split(":")[1])
                        except ValueError:
                            print(f"Could not parse MAX_FORCE: {line}")
                    elif line.startswith("MAX_STRAIN:"):
                        try:
                            arduino_max_strain_val = float(line.split(":")[1])
                        except ValueError:
                            print(f"Could not parse MAX_STRAIN: {line}")
                    elif line.startswith("FINAL_FORCE:"):
                        try:
                            arduino_final_force_val = float(line.split(":")[1])
                        except ValueError:
                            print(f"Could not parse FINAL_FORCE: {line}")
                    elif line.startswith("FINAL_STRAIN:"):
                        try:
                            arduino_final_strain_val = float(line.split(":")[1])
                        except ValueError:
                            print(f"Could not parse FINAL_STRAIN: {line}")

                    elif self.test_running and line.replace('.', '', 1).isdigit():
                        try:
                            force = float(line)
                            self.serial_signals.data_received.emit(force, steps)
                            steps += 1
                        except ValueError:
                            print(f"Received non-float numeric data during test: {line}")

                except serial.SerialException as e:
                    print(f"Serial communication error in read_serial: {e}")
                    if self.serial_port and self.serial_port.is_open:
                        self.serial_port.close() # Close port on error to prevent further issues
                    self.test_running = False # Stop test if serial error occurs
                    break # Exit thread loop
                except Exception as e:
                    print(f"General error in read_serial: {e}")
            time.sleep(0.01) # Short delay to prevent busy-waiting and allow other threads to run

    def update_graph(self, force, steps):
        """Slot to update the graphs with new force and strain (steps) data."""
        if self.test_running:
            self.current_graph_data.append((steps, force)) # Append to the current test's data list
            
            x_data = [d[0] for d in self.current_graph_data]
            y_data = [d[1] for d in self.current_graph_data]
            
            # Update the real-time graph on the Execution tab
            self.graph_curve.setData(x_data, y_data)
            self.current_test_plot_widget.enableAutoRange(axis='y', enable=True)
            self.current_test_plot_widget.enableAutoRange(axis='x', enable=True)

            # Update the corresponding curve on the "Previous Graphs" tab
            if self.all_graphs_data and self.all_graphs_data[-1]['curve']:
                self.all_graphs_data[-1]['curve'].setData(x_data, y_data)
                self.all_tests_plot_widget.enableAutoRange(axis='y', enable=True)
                self.all_tests_plot_widget.enableAutoRange(axis='x', enable=True)


    def handle_test_end(self, max_force, max_strain, force_end, strain_end):
        """
        Slot called when the "TEST_END" signal is received from the serial thread.
        This updates the UI with the final results and prepares for the next test.
        """
        QMessageBox.information(self, "Test Finished", "Test completed successfully.")
        self.test_running = False # Reset the flag

        # Add the collected result to the tables and update statistics
        self.add_test_result(self.current_sample_name, max_force, max_strain, force_end, strain_end)
        self.current_sample_name = "N/A" # Reset sample name for next test
        self.tabs.setCurrentWidget(self.result_tab) # Switch to the results tab


    def add_test_result(self, sample_name, max_force, max_strain, force_end, strain_end):
        """Adds a new row to both test results tables and updates the internal results list."""
        # Append to internal list for statistics calculation
        self.results.append((sample_name, max_force, max_strain, force_end, strain_end))

        # Add to Execution tab's results table
        exec_row_pos = self.exec_results_table.rowCount()
        self.exec_results_table.insertRow(exec_row_pos)
        self.exec_results_table.setItem(exec_row_pos, 0, QTableWidgetItem(sample_name))
        self.exec_results_table.setItem(exec_row_pos, 1, QTableWidgetItem(f"{max_force:.2f}"))
        self.exec_results_table.setItem(exec_row_pos, 2, QTableWidgetItem(f"{max_strain:.2f}"))
        self.exec_results_table.setItem(exec_row_pos, 3, QTableWidgetItem(f"{force_end:.2f}"))
        self.exec_results_table.setItem(exec_row_pos, 4, QTableWidgetItem(f"{strain_end:.2f}"))

        # Add to Result tab's results table
        result_tab_row_pos = self.result_tab_results_table.rowCount()
        self.result_tab_results_table.insertRow(result_tab_row_pos)
        self.result_tab_results_table.setItem(result_tab_row_pos, 0, QTableWidgetItem(sample_name))
        self.result_tab_results_table.setItem(result_tab_row_pos, 1, QTableWidgetItem(f"{max_force:.2f}"))
        self.result_tab_results_table.setItem(result_tab_row_pos, 2, QTableWidgetItem(f"{max_strain:.2f}"))
        self.result_tab_results_table.setItem(result_tab_row_pos, 3, QTableWidgetItem(f"{force_end:.2f}"))
        self.result_tab_results_table.setItem(result_tab_row_pos, 4, QTableWidgetItem(f"{strain_end:.2f}"))

        # Add to the series test tree
        tree_item = QTreeWidgetItem(self.series_test_tree)
        tree_item.setText(0, sample_name)
        self.series_test_tree.addTopLevelItem(tree_item)
        self.series_test_tree.expandAll()

        self.update_statistics()
        
        # Switch to the result tab after a test ends and data is added
        self.tabs.setCurrentWidget(self.result_tab)


    def update_statistics(self):
        """Calculates and displays average, standard deviation, and coefficient of variation."""
        if not self.results:
            # Clear tables if no results
            for table in [self.exec_stats_table, self.result_tab_stats_table]:
                for row in range(table.rowCount()):
                    for col in range(table.columnCount()):
                        table.setItem(row, col, QTableWidgetItem(""))
            return

        # Extract data for calculations
        # Note: self.results stores (sample_name, max_force, max_strain, force_end, strain_end)
        max_forces = [res[1] for res in self.results]
        max_strains = [res[2] for res in self.results]
        end_forces = [res[3] for res in self.results]
        end_strains = [res[4] for res in self.results]

        all_data_columns = [max_forces, max_strains, end_forces, end_strains]

        # Update both statistics tables
        for table in [self.exec_stats_table, self.result_tab_stats_table]:
            for col_idx, values in enumerate(all_data_columns):
                if not values:
                    avg, std, var_coeff = 0.0, 0.0, 0.0
                else:
                    avg = statistics.mean(values)
                    std = statistics.stdev(values) if len(values) > 1 else 0.0
                    var_coeff = (std / avg * 100) if avg != 0 else 0.0

                table.setItem(0, col_idx, QTableWidgetItem(f"{avg:.2f}"))
                table.setItem(1, col_idx, QTableWidgetItem(f"{std:.2f}"))
                table.setItem(2, col_idx, QTableWidgetItem(f"{var_coeff:.2f}%"))

    def showMainPage(self):
        """Switches the QStackedWidget to display the main application page."""
        self.stack.setCurrentWidget(self.main_page)

    def show_login_dialog(self):
        """Displays the login dialog and handles login outcome."""
        login_dialog = LoginDialog(self)
        if login_dialog.exec_() == QDialog.Accepted:
            self.logged_in = True
            # Show logout button, hide login button
            self.login_tool_btn.setVisible(False)
            self.logout_tool_btn.setVisible(True)
            QMessageBox.information(self, "Login Status", "You are now logged in.")
            
    def logout(self):
        """Handles user logout."""
        if self.logged_in:
            self.logged_in = False
            # Show login button, hide logout button
            self.login_tool_btn.setVisible(True)
            self.logout_tool_btn.setVisible(False)
            QMessageBox.information(self, "Logout Status", "You have been logged out.")
            self.reset_all() # Reset all data upon logout
            self.tabs.setCurrentWidget(self.wizard_tab) # Go back to wizard tab

    def closeEvent(self, event):
        """Handles the window close event to ensure serial port is closed."""
        if self.serial_port and self.serial_port.is_open:
            try:
                self.serial_port.close()
                print("Serial port closed.")
            except Exception as e:
                print(f"Error closing serial port: {e}")
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = TestXpertGUI()
    window.show()
    sys.exit(app.exec_())