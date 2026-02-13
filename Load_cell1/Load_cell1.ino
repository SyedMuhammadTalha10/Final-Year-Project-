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
const int microsteps = 1;

float preSpeed = 10.0;      
float testSpeed = 5.0;    
float returnSpeed = 500.0; 
float linearSpeed = 5.0;   
float stepDistance;
int speedDelay = 500;

bool testRunning = false;
bool returningHome = false;

long startPositionSteps = 0;
long currentPositionSteps = 0;

float maxForce = 0.0;
float previousForce = 0.0;

const float startForceThreshold = 0.5;  
const float forceDropPercentage = 30.0;

// Force display timing
const unsigned long forceInterval = 100;
unsigned long lastForceTime = 0;

void setup() {
  pinMode(STEP_PIN, OUTPUT);
  pinMode(DIR_PIN, OUTPUT);

  Serial.begin(9600);

  scale.begin(DOUT, CLK);
  scale.set_scale(685200.0);
  scale.tare();

  stepDistance = pitch / (stepsPerRev * microsteps);

  Serial.println("Texture Analyzer Ready.");
  Serial.println("Type 's' to start test.");
}

void loop() {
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

      if (force < (previousForce * (1.0 - forceDropPercentage / 100.0)) && force >= startForceThreshold) {
        Serial.println("Sudden force drop detected. Test ending...");
        testRunning = false;
        returningHome = true;
        delay(500);
        Serial.print("Maximum Load Recorded: ");
        Serial.print(maxForce, 2);
        Serial.println(" N");
        Serial.println("Returning to start position...");
        linearSpeed = returnSpeed;
        updateSpeedDelay();
      }

      previousForce = force;
    }

    digitalWrite(DIR_PIN, LOW);  // DOWNWARD during test
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(speedDelay);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(speedDelay);

    currentPositionSteps++;
  }

  if (returningHome) {
    digitalWrite(DIR_PIN, HIGH);  // UPWARD to return
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(speedDelay);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(speedDelay);

    currentPositionSteps--;

    if (currentPositionSteps <= startPositionSteps) {
      Serial.println("Returned to start position.");
      returningHome = false;
    }
  }
}

void handleSerial() {
  if (Serial.available()) {
    char cmd = Serial.read();
    if (cmd == 's' && !testRunning && !returningHome) {
      startTest();
    }
  }
}

void updateSpeedDelay() {
  float stepsPerMinute = linearSpeed / stepDistance;
  float stepsPerSecond = stepsPerMinute / 60.0;
  speedDelay = 1000000.0 / (2.0 * stepsPerSecond);
}

float getForce() {
  if (scale.is_ready()) {
    float reading = scale.read();
    float mass = (reading - scale.get_offset()) / scale.get_scale();
    float force_N = mass * 9.81;
    if (force_N < 0) force_N *= -1;  // Show compression force as positive
    return force_N;
  }
  return 0.0;
}

void startTest() {
  Serial.println("Starting Texture Test...");
  linearSpeed = preSpeed;
  updateSpeedDelay();
  startPositionSteps = currentPositionSteps;
  maxForce = 0.0;
  previousForce = 0.0;
  testRunning = true;
}
