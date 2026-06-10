#include <SoftwareSerial.h>

// Define SoftwareSerial pins: RX = Pin 2, TX = Pin 3
SoftwareSerial nanoSerial(2, 3); 

void setup() {
  // Hardware serial for PC debugging (works when Nano USB is plugged in)
  Serial.begin(9600);
  Serial.println("--- Arduino Nano (Slave) Initialized ---");

  // Software serial for communicating with the Uno
  nanoSerial.begin(9600);
}

void loop() {
  // Check if data has arrived from the Uno
  if (nanoSerial.available()) {
    // Read the incoming string until the newline character
    String incoming = nanoSerial.readStringUntil('\n');
    incoming.trim(); // Strip hidden whitespace/carriage returns
    
    Serial.print("Nano received: ");
    Serial.println(incoming);

    // If the message matches "Ping", transmit "Pong" back
    if (incoming == "Ping") {
      nanoSerial.println("Pong");
      Serial.println("Nano sent reply: [Pong]");
    }
  }
}