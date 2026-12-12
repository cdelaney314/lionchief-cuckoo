// Village lights: drives the building LEDs for the Christmas village.
//
// The Raspberry Pi decides the colours and sends one JSON object per line over
// USB serial (115200 baud). This sketch decodes it and shows it.
//
//   {"id":"berkeley","rgb":[255,0,0],"fx":"flash"}     fx: "steady" or "flash"
//
// Replies with one JSON line: {"ok":true,"id":"berkeley"} or {"ok":false,"error":"..."}
// Sends {"ready":true} at startup.
//
// Library (Arduino IDE > Tools > Manage Libraries): ArduinoJson by Benoit Blanchon (v7)
//
// Wiring (Berkeley beacon: plain RGB LED, common cathode):
//   red leg   -> 220 ohm resistor -> pin 9
//   green leg -> 220 ohm resistor -> pin 10   (optional: the beacon only uses red and blue)
//   blue leg  -> 220 ohm resistor -> pin 11
//   longest (common) leg -> GND
// For a common-anode LED, connect the common leg to 5V and set COMMON_ANODE to true.

#include <ArduinoJson.h>

// ---- Berkeley Building beacon ----
const uint8_t BERKELEY_R = 9;            // all three are PWM pins on the Uno
const uint8_t BERKELEY_G = 10;
const uint8_t BERKELEY_B = 11;
const bool COMMON_ANODE = false;

const uint8_t BRIGHTNESS = 255;          // 0-255, scales every colour
const unsigned long FLASH_MS = 700;      // on for this long, then off for this long

struct Look {
  uint8_t r, g, b;
  bool flash;
};
Look berkeleyLook = {0, 0, 0, false};    // dark until the Pi says otherwise

char line[128];
uint8_t lineLen = 0;
bool lineTooLong = false;

// ---- LED output ----
void writeChannel(uint8_t pin, uint8_t level) {
  uint8_t v = (uint16_t)level * BRIGHTNESS / 255;
  analogWrite(pin, COMMON_ANODE ? 255 - v : v);
}

void showBerkeley() {
  const Look &look = berkeleyLook;
  bool on = !look.flash || (millis() / FLASH_MS) % 2 == 0;
  writeChannel(BERKELEY_R, on ? look.r : 0);
  writeChannel(BERKELEY_G, on ? look.g : 0);
  writeChannel(BERKELEY_B, on ? look.b : 0);
}

// ---- Serial JSON in ----
void replyError(const char *msg) {
  Serial.print(F("{\"ok\":false,\"error\":\""));
  Serial.print(msg);
  Serial.println(F("\"}"));
}

void handleLine(char *text) {
  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, text);
  if (err) {
    replyError(err.c_str());
    return;
  }

  const char *id = doc["id"] | "";
  JsonArray rgb = doc["rgb"];
  if (rgb.isNull() || rgb.size() != 3) {
    replyError("rgb must be [r,g,b]");
    return;
  }
  const char *fx = doc["fx"] | "steady";
  if (strcmp(fx, "steady") != 0 && strcmp(fx, "flash") != 0) {
    replyError("fx must be steady or flash");
    return;
  }
  Look look = {
    (uint8_t)constrain(rgb[0] | 0, 0, 255),
    (uint8_t)constrain(rgb[1] | 0, 0, 255),
    (uint8_t)constrain(rgb[2] | 0, 0, 255),
    strcmp(fx, "flash") == 0
  };

  if (strcmp(id, "berkeley") == 0) {
    berkeleyLook = look;
  } else {
    replyError("unknown id");
    return;
  }
  Serial.print(F("{\"ok\":true,\"id\":\""));
  Serial.print(id);
  Serial.println(F("\"}"));
}

void readSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (lineTooLong) {
        replyError("line too long");
      } else if (lineLen > 0) {
        line[lineLen] = '\0';
        handleLine(line);
      }
      lineLen = 0;
      lineTooLong = false;
    } else if (lineLen < sizeof(line) - 1) {
      line[lineLen++] = c;
    } else {
      lineTooLong = true;   // keep reading until the newline, then report
    }
  }
}

void setup() {
  pinMode(BERKELEY_R, OUTPUT);
  pinMode(BERKELEY_G, OUTPUT);
  pinMode(BERKELEY_B, OUTPUT);
  showBerkeley();                        // start dark
  Serial.begin(115200);
  Serial.println(F("{\"ready\":true}"));
}

void loop() {
  readSerial();
  showBerkeley();
}
