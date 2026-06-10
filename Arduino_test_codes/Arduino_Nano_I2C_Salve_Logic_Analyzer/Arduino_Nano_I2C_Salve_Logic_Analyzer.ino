#include <Wire.h>

#define SLAVE_ADDR  0x50  // The unique address of this Nano

void setup() {
  // Initialize Serial to print out what we receive
  Serial.begin(115200);
  while (!Serial) { ; } 
  Serial.println("--- Slave Nano Initializing ---");

  // Join the I2C bus using our designated slave address
  Wire.begin(SLAVE_ADDR);        
  
  // Register the interrupt function to trigger when data is received
  Wire.onReceive(receiveEvent);
  
  Serial.println("Slave Nano Ready. Waiting for Master...");
}

void loop() {
  // Keep the main loop completely empty! 
  // Everything happens inside the interrupt event below.
  delay(100);
}

// This hardware interrupt runs automatically whenever the Master sends bytes
void receiveEvent(int howMany) {
  Serial.print("Received Data from Master: '");
  
  while (Wire.available()) {
    char c = Wire.read(); // Read the incoming character byte
    Serial.print(c);      // Print it to the Nano's Serial Monitor
  }
  
  Serial.println("'");
}