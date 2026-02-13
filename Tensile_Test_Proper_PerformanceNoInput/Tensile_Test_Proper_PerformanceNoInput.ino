#include "HX711.h"

// HX711 pins
#define DOUT 6
#define CLK 7

// Stepper motor pins
#define STEP_PIN 2
#define DIR_PIN 3

HX711 scale;

// Leadscrew & motor parameters
const float pitch = 5.0;
const int stepsPerRev = 200;
const int microsteps = 16;

float preSpeed = 20.0;
float testSpeed = 50.0;
float returnSpeed = 500.0;
float preLoadThreshold = 0.5;

float linearSpeed = 20.0;
float stepDistance;
int speedDelay = 500;

bool testRunning = false;
bool returningHome = false;
bool inputsComplete = false;

long startPositionSteps = 0;
long currentPositionSteps = 0;

float maxForce = 0.0;
float previousForce = 0.0;

const float forceDropPercentage = 30.0;

const unsigned long forceInterval = 100;
unsigned long lastForceTime = 0;

String inputBuffer = "";
int inputStep = 0;

void setup() {
  pinMode(STEP_PIN, OUTPUT);
  pinMode(DIR_PIN, OUTPUT);

  Serial.begin(9600);

  scale.begin(DOUT, CLK);
  scale.set_scale(685200.0);
  scale.tare();

  stepDistance = pitch / (stepsPerRev * microsteps);

  Serial.println("Tensile Test Machine Ready.");
  Serial.println("Enter Pre-Load Speed (mm/min):");
}

void loop() {
  handleSerial();

  if (testRunning) {
    unsigned long now = millis();
    if (now - lastForceTime >= forceInterval) {
      lastForceTime = now;
      float force = getForce();
      Serial.print("Force (N): ");
      Serial.println(force, 2);

      if (force >= preLoadThreshold && linearSpeed != testSpeed) {
        linearSpeed = testSpeed;
        updateSpeedDelay();
        Serial.println("Test-speed engaged...");
      }

      if (force > maxForce) {
        maxForce = force;
      }

      if (force < (previousForce * (1.0 - forceDropPercentage / 100.0)) && force >= preLoadThreshold) {
        Serial.println("Sudden force drop detected. Test ending...");
        testRunning = false;
        returningHome = true;
        delay(500);
        Serial.print("Maximum Tensile Load Recorded: ");
        Serial.print(maxForce, 2);
        Serial.println(" N");
        Serial.println("Returning to start position...");
        linearSpeed = returnSpeed;
        updateSpeedDelay();
      }

      previousForce = force;
    }

    digitalWrite(DIR_PIN, HIGH);
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(speedDelay);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(speedDelay);

    currentPositionSteps++;
  }

  if (returningHome) {
    digitalWrite(DIR_PIN, LOW);
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(speedDelay);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(speedDelay);

    currentPositionSteps--;

    if (currentPositionSteps <= startPositionSteps) {
      Serial.println("Returned to start position.");
      returningHome = false;
      Serial.println("Type 't' to start test, or 'r' to reset inputs.");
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
    else if (c == 't' && inputsComplete && !testRunning && !returningHome) {
      startTensileTest();
    } 
    else if (c == 'r' && !testRunning && !returningHome) {
      Serial.println("Resetting parameters...");
      inputsComplete = false;
      inputStep = 0;
      Serial.println("Enter Pre-Load Speed (mm/min):");
    } 
    else {
      inputBuffer += c;
    }
  }
}

void processInput(String input) {
  input.trim();
  if (input.length() == 0) return;

  float value = input.toFloat();

  if (inputStep == 0) {
    preSpeed = value;
    Serial.print("Pre-Load Speed set to: ");
    Serial.print(preSpeed);
    Serial.println(" mm/min");
    Serial.println("Enter Test Speed (mm/min):");
    inputStep++;
  } 
  else if (inputStep == 1) {
    testSpeed = value;
    Serial.print("Test Speed set to: ");
    Serial.print(testSpeed);
    Serial.println(" mm/min");
    Serial.println("Enter Pre-Load Force Threshold (N):");
    inputStep++;
  } 
  else if (inputStep == 2) {
    preLoadThreshold = value;
    Serial.print("Pre-Load Threshold set to: ");
    Serial.print(preLoadThreshold);
    Serial.println(" N");
    Serial.println("Type 't' to start the test, or 'r' to reset inputs.");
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

void startTensileTest() {
  Serial.println("Starting Tensile Test...");
  linearSpeed = preSpeed;
  updateSpeedDelay();
  startPositionSteps = currentPositionSteps;
  maxForce = 0.0;
  previousForce = 0.0;
  testRunning = true;
}
