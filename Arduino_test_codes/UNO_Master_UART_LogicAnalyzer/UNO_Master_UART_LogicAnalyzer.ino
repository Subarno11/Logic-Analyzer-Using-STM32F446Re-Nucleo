#include <SoftwareSerial.h>

// Define SoftwareSerial pins: RX = Pin 2, TX = Pin 3
SoftwareSerial unoSerial(2, 3); 

void setup() {
  // Hardware serial for PC Serial Monitor debugging
  Serial.begin(9600);
  Serial.println("--- Arduino Uno (Master) Initialized ---");

  // Software serial for communicating with the Nano
  unoSerial.begin(9600);
}

void loop() {
  // 1. Send data to the Nano via SoftwareSerial
  Serial.println("Uno sending: [Ping]");
  unoSerial.println("Ping");

  // 2. Give the Nano a brief moment to process and reply
  delay(200); 

  // 3. Read the response coming back from the Nano
  if (unoSerial.available()) {
    Serial.print("Uno received back: ");
    while (unoSerial.available()) {
      char c = unoSerial.read();
      Serial.print(c);
    }
    Serial.println(); 
  } else {
    Serial.println("Uno warning: No response from Nano.");
  }

  delay(500); 
}