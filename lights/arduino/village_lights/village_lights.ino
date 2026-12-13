// Village lights: drives the building LEDs for the Christmas village.
//
// The Raspberry Pi decides the colours and sends one JSON object per line over
// USB serial (115200 baud). This sketch decodes it and shows it.
//
//   {"id":"berkeley","rgb":[255,0,0],"fx":"flash"}     fx: "steady" or "flash"
//   {"id":"hancock","rgb":[0,255,0],"fx":"steady"}
//
// Replies with one JSON line: {"ok":true,"id":"..."} or {"ok":false,"error":"..."}
// Sends {"ready":true} at startup.
//
// Library (Arduino IDE > Sketch > Include Library > Manage Libraries):
//   ArduinoJson by Benoit Blanchon (v7)
//
// Wiring: plain 4-leg RGB LEDs, common cathode. Each colour leg goes through
// its own 220 ohm resistor to the pin below; the longest (common) leg to GND.
//   Berkeley beacon (weather):  red -> 9,  green -> 10 (optional), blue -> 11
//   Hancock Tower (CheerLights): red -> 5, green -> 6,             blue -> 3
// All six are PWM pins on the Uno. For common-anode LEDs, put the common leg
// on 5V and set COMMON_ANODE to true.

#include <ArduinoJson.h>

const bool COMMON_ANODE = false;
const uint8_t BRIGHTNESS = 255;          // 0-255, scales every colour
const unsigned long FLASH_MS = 700;      // on for this long, then off for this long

struct Look {
  uint8_t r, g, b;
  bool flash;
};

struct Building {
  const char *id;
  uint8_t pinR, pinG, pinB;
  Look look;                             // dark until the Pi says otherwise
};

Building buildings[] = {
  {"berkeley", 9, 10, 11, {0, 0, 0, false}},
  {"hancock",  5,  6,  3, {0, 0, 0, false}},
};
const uint8_t NUM_BUILDINGS = sizeof(buildings) / sizeof(buildings[0]);

char line[128];
uint8_t lineLen = 0;
bool lineTooLong = false;

// ---- LED output ----
void writeChannel(uint8_t pin, uint8_t level) {
  uint8_t v = (uint16_t)level * BRIGHTNESS / 255;
  analogWrite(pin, COMMON_ANODE ? 255 - v : v);
}

void showAll() {
  bool flashOn = (millis() / FLASH_MS) % 2 == 0;
  for (uint8_t i = 0; i < NUM_BUILDINGS; i++) {
    const Building &b = buildings[i];
    bool on = !b.look.flash || flashOn;
    writeChannel(b.pinR, on ? b.look.r : 0);
    writeChannel(b.pinG, on ? b.look.g : 0);
    writeChannel(b.pinB, on ? b.look.b : 0);
  }
}

Building *findBuilding(const char *id) {
  for (uint8_t i = 0; i < NUM_BUILDINGS; i++) {
    if (strcmp(buildings[i].id, id) == 0) return &buildings[i];
  }
  return nullptr;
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
  Building *building = findBuilding(id);
  if (building == nullptr) {
    replyError("unknown id");
    return;
  }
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

  building->look = {
    (uint8_t)constrain(rgb[0] | 0, 0, 255),
    (uint8_t)constrain(rgb[1] | 0, 0, 255),
    (uint8_t)constrain(rgb[2] | 0, 0, 255),
    strcmp(fx, "flash") == 0
  };
  Serial.print(F("{\"ok\":true,\"id\":\""));
  Serial.print(building->id);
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
  for (uint8_t i = 0; i < NUM_BUILDINGS; i++) {
    pinMode(buildings[i].pinR, OUTPUT);
    pinMode(buildings[i].pinG, OUTPUT);
    pinMode(buildings[i].pinB, OUTPUT);
  }
  showAll();                             // start dark
  Serial.begin(115200);
  Serial.println(F("{\"ready\":true}"));
}

void loop() {
  readSerial();
  showAll();
}
