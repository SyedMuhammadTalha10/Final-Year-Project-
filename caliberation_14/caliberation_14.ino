#include "HX711.h"

#define DOUT  2
#define CLK   3

HX711 scale;

void setup() {
  Serial.begin(9600);
  scale.begin(DOUT, CLK);

  scale.set_scale(685200.0);  // Your calibration factor
  scale.tare();

  Serial.println("Scale ready. Place weight.");
}

void loop() {
  float weight = scale.get_units(10);  // Average of 10 readings

  Serial.print("Weight: ");
  Serial.print(weight, 2);
  Serial.println(" kg");

  delay(1000);
}
