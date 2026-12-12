// Wiring test for the Berkeley beacon (plain RGB LED, common cathode).
// Blinks the red part of the LED once a second.
//
// Wiring: red leg -> 220 ohm resistor -> pin 9; longest (common) leg -> GND.

const uint8_t RED_PIN = 9;

void setup() {
  pinMode(RED_PIN, OUTPUT);
}

void loop() {
  digitalWrite(RED_PIN, HIGH);   // on
  delay(1000);
  digitalWrite(RED_PIN, LOW);    // off
  delay(1000);
}
