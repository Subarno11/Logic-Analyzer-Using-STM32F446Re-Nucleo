#include <Wire.h>

#define TARGET_SLAVE_ADDR  0x50  // Example I2C Address
unsigned long previousMillis = 0;
const long interval = 1000;      // Send data every 1000ms (1 second)

void setup() {
  Serial.begin(115200);
  while (!Serial) { ; } 
  Serial.println("--- Master Uno Initializing ---");

  Wire.begin(); // Initialize I2C hardware first
  
  // --- HARDWARE REGISTER OVERRIDE FOR TRUE 10 kHz ---
  // Set I2C Prescaler to 4 by setting bit TWPS0 in the TWSR register
  TWSR = (1 << TWPS0); 
  
  // Set Bit Rate Register to 198
  // Calculation: 16,000,000 / (16 + 2 * 198 * 4) = 10,000 Hz
  TWBR = 198;          
  
  Serial.println("Master Uno Forcefully Locked to 10 kHz via Registers.");
}

void loop() {
  unsigned long currentMillis = millis();

  // Non-blocking timer to transmit data every 1 second
  if (currentMillis - previousMillis >= interval) {
    previousMillis = currentMillis;

    Serial.println("Transmitting I2C Payload: 'Hello'...");

    // Start the standard I2C frame transmission sequence
    Wire.beginTransmission(TARGET_SLAVE_ADDR);
    
    // Write out the raw byte characters
    Wire.write('H');
    Wire.write('e');
    Wire.write('l');
    Wire.write('l');
    Wire.write('o');
    
    // Complete frame transmission and release lines back to high state
    byte busStatus = Wire.endTransmission();

    // Print transmission status code to monitor for quick debugging
    // 0 = Success | 4 = Bus Error / Timeout / Disconnected
    Serial.print("Transmission Status Code: ");
    Serial.println(busStatus);
    Serial.println("---------------------------------------");
  }
}