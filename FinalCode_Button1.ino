#include "HX711.h"

// HX711 pins
#define DOUT 6
#define CLK 7

// Stepper motor pins
#define STEP_PIN 2
#define DIR_PIN 3

// Push button pins
#define BUTTON_PIN 8       // Forward (down) movement
#define BUTTON_PIN_REV 9   // Reverse (up) movement

HX711 scale;

// Leadscrew & motor parameters
const float pitch = 5.0;
const int stepsPerRev = 200;
const int microsteps = 16;

// General variables
float preSpeed = 5.0;
float testSpeed = 10.0;
float returnSpeed = 500.0;
float startForceThreshold = 0.5;
float originalLength = 50.0;  // Original length in mm

float linearSpeed = 5.0;
float stepDistance;
int speedDelay = 500;

bool testRunning = false;
bool returningHome = false;
bool inputsComplete = false;
bool tensileMode = false;

long startPositionSteps = 0;
long currentPositionSteps = 0;

float maxForce = 0.0;
float previousForce = 0.0;
float maxStrain = 0.0;
float endForce = 0.0;
float endStrain = 0.0;

const float forceDropPercentage = 30.0;
const unsigned long forceInterval = 100;
unsigned long lastForceTime = 0;

String inputBuffer = "";
int inputStep = 0;

void setup() {
  pinMode(STEP_PIN, OUTPUT);
  pinMode(DIR_PIN, OUTPUT);
  pinMode(BUTTON_PIN, INPUT);      // Forward button
  pinMode(BUTTON_PIN_REV, INPUT);  // Reverse button

  Serial.begin(9600);

  scale.begin(DOUT, CLK);
  scale.set_scale(685200.0);
  scale.tare();

  stepDistance = pitch / (stepsPerRev * microsteps);

  Serial.println("Universal Texture Analyzer Ready.");
  Serial.println("Type 't' for Tensile Test, 's' for Cookie Compression Test.");
}

void loop() {
  // Manual motor control with push buttons (HIGH = move)
  if (digitalRead(BUTTON_PIN) == HIGH && !testRunning && !returningHome) { 
    digitalWrite(DIR_PIN, HIGH); // Downward direction
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(500);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(500);
  }
  else if (digitalRead(BUTTON_PIN_REV) == HIGH && !testRunning && !returningHome) {
    digitalWrite(DIR_PIN, LOW); // Upward direction
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(500);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(500);
  }

  handleSerial();

  if (testRunning) {
    unsigned long now = millis();
    if (now - lastForceTime >= forceInterval) {
      lastForceTime = now;
      float force = getForce();
      Serial.println(force, 2);

      if (force >= startForceThreshold && linearSpeed != testSpeed) {
        linearSpeed = testSpeed;
        updateSpeedDelay();
        Serial.println("Test-speed engaged...");
      }

      if (force > maxForce) {
        maxForce = force;
      }
      float currentStrain = (currentPositionSteps - startPositionSteps) * stepDistance;
      if (currentStrain > maxStrain) {
        maxStrain = currentStrain;
      }

      if (previousForce > 0 && force < (previousForce * (1.0 - forceDropPercentage / 100.0)) && force >= startForceThreshold) {
        Serial.println("Sudden force drop detected. Test ending...");
        testRunning = false;
        returningHome = true;
        delay(500);

        endForce = force;
        endStrain = currentStrain;

        Serial.print("MAX_FORCE:"); Serial.println(maxForce, 2);
        Serial.print("MAX_STRAIN:"); Serial.println(maxStrain, 2);
        Serial.print("FINAL_FORCE:"); Serial.println(endForce, 2);
        Serial.print("FINAL_STRAIN:"); Serial.println(endStrain, 2);
        Serial.println("TEST_END");

        Serial.println("Returning to start position...");
        linearSpeed = returnSpeed;
        updateSpeedDelay();
      }

      previousForce = force;
    }

    digitalWrite(DIR_PIN, tensileMode ? HIGH : LOW);
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(speedDelay);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(speedDelay);
    currentPositionSteps++;
  }

  if (returningHome) {
    digitalWrite(DIR_PIN, tensileMode ? LOW : HIGH);
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(speedDelay);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(speedDelay);

    currentPositionSteps--;

    if (currentPositionSteps <= startPositionSteps) {
      Serial.println("Returned to start position.");
      returningHome = false;
      Serial.println("Type 's' for Cookie Test, 't' for Tensile Test.");
    }
  }
}

void handleSerial() {
  if (Serial.available()) {
    char c = Serial.read();

    if (c == '\n' || c == '\r') {
      processInput(inputBuffer);
      inputBuffer = "";
    }
    else if (c == 's' && !testRunning && !returningHome) {
      tensileMode = false;
      Serial.println("Cookie Compression Mode Selected.");
      requestInputs();
    }
    else if (c == 't' && !testRunning && !returningHome) {
      tensileMode = true;
      Serial.println("Tensile Test Mode Selected.");
      requestInputs();
    }
    else if (c == 'r' && !testRunning && !returningHome) {
      Serial.println("Resetting inputs...");
      requestInputs();
    }
    else if (c == '1' && inputsComplete && !testRunning && !returningHome) {
      startTest();
    }
    else {
      inputBuffer += c;
    }
  }
}

void requestInputs() {
  inputsComplete = false;
  inputStep = 0;
  Serial.println("Enter Pre-Load Speed (mm/min):");
}

void processInput(String input) {
  input.trim();
  if (input.length() == 0) return;

  float value = input.toFloat();

  if (inputStep == 0) {
    preSpeed = value;
    Serial.print("Pre-Load Speed set to: ");
    Serial.println(preSpeed);
    Serial.println("Enter Test Speed (mm/min):");
    inputStep++;
  }
  else if (inputStep == 1) {
    testSpeed = value;
    Serial.print("Test Speed set to: ");
    Serial.println(testSpeed);
    Serial.println("Enter Return Speed (mm/min):");
    inputStep++;
  }
  else if (inputStep == 2) {
    returnSpeed = value;
    Serial.print("Return Speed set to: ");
    Serial.println(returnSpeed);
    Serial.println("Enter Start Force Threshold (N):");
    inputStep++;
  }
  else if (inputStep == 3) {
    startForceThreshold = value;
    Serial.print("Start Force Threshold set to: ");
    Serial.println(startForceThreshold);
    Serial.println("Enter Original Sample Length (mm):");
    inputStep++;
  }
  else if (inputStep == 4) {
    originalLength = value;
    Serial.print("Original Length set to: ");
    Serial.println(originalLength);
    Serial.println("Type '1' to start test or 'r' to reset.");
    inputsComplete = true;
    inputStep = 0;
  }
}

void updateSpeedDelay() {
  float stepsPerMinute = linearSpeed / stepDistance;
  float stepsPerSecond = stepsPerMinute / 60.0;
  if (stepsPerSecond <= 0) stepsPerSecond = 1;
  speedDelay = 1000000.0 / (2.0 * stepsPerSecond);
}

float getForce() {
  if (scale.is_ready()) {
    float reading = scale.read();
    float mass = (reading - scale.get_offset()) / scale.get_scale();
    float force_N = mass * 9.81;
    if (force_N < 0) force_N *= -1;
    return force_N;
  }
  return 0.0;
}

void startTest() {
  Serial.println("Starting Test...");
  linearSpeed = preSpeed;
  updateSpeedDelay();
  startPositionSteps = currentPositionSteps;
  maxForce = 0.0;
  previousForce = 0.0;
  maxStrain = 0.0;
  endForce = 0.0;
  endStrain = 0.0;
  testRunning = true; 
}
