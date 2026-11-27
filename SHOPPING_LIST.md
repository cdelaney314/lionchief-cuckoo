# Christmas Village Shopping List

Check off what you already have; order the rest.

## Raspberry Pi (verify the CanaKit parts)
- [ ] Raspberry Pi 3 (Model B or B+). Built-in Bluetooth and Wi-Fi, so no extra adapters needed
- [ ] Pi power supply (micro-USB, 2.5A, came with the CanaKit)
- [ ] microSD card, 16GB+ (you'll re-flash it with the current Raspberry Pi OS)
- [ ] Case

## Train stop sensor
- [ ] **IR break-beam sensor pair** (Adafruit 3mm or 5mm), my pick
- *or* [ ] Reed switch + small neodymium magnet (hidden option; magnet sticks under the train)

## Big red demo button
- [ ] **Big red momentary push button** (60mm or 100mm dome style)
  - Must be **momentary** (springs back). **Don't buy a mushroom "emergency stop" button**: those latch down and need a twist to release.
  - If it lights up, check the LED voltage. Many are 12V, which the Pi can't drive directly. Get an unlit one or a 5V version.
- [ ] Box or enclosure to mount it in (some come pre-mounted in a box)

## LED lights (Berkeley weather beacon + Prudential top)
- [ ] WS2812B ("NeoPixel") LED strip, 1m, 60 LEDs/m (enough to cut for both buildings)
- [ ] 5V power supply, 4A, with barrel plug
- [ ] Female barrel-jack-to-screw-terminal adapter (to wire that supply in)
- [ ] 74AHCT125 level-shifter chip (converts the Pi's 3.3V data signal to 5V for the LEDs)
- [ ] 330Ω resistor (on the LED data line)
- [ ] 1000µF capacitor, 6.3V or higher (across the LED power)

## Wiring
- [ ] Jumper wires: female-to-female and female-to-male
- [ ] 22 AWG stranded hookup wire, a few colors, ~25 ft total (to reach the sensor, button and buildings)
- [ ] Small breadboard *or* a solder-able "perma-proto" board for a permanent build
- [ ] Heat-shrink tubing or electrical tape
- [ ] Optional: plug-in connectors (JST or screw terminals) so the buildings can unplug for storage

## 3D printing
- [ ] Access to a 3D printer (note its build size, which decides how many sections the buildings print in)
- [ ] Filament for the building bodies (tan/stone for the Berkeley, gray for the Pru)
- [ ] **Translucent white or clear** filament for the beacon spire and the Pru's lit top
- [ ] Super glue or plastic cement for joining sections

## Tools
- [ ] Soldering iron + solder
- [ ] Wire strippers / cutters
- [ ] Small screwdrivers
- [ ] Optional: multimeter (very handy for troubleshooting)
