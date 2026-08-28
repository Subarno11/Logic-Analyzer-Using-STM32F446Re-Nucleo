#include <SPI.h>

const int slaveSelectPin = 10;
byte counter = 0;

void setup() {
  Serial.begin(9600);
  pinMode(slaveSelectPin, OUTPUT);
  digitalWrite(slaveSelectPin, HIGH);

  SPI.begin();
  delay(10);  // let SPI.begin() finish

  // Manually override AFTER SPI.begin()
  SPCR = SPCR | 0b00000011;   // SPR1=1, SPR0=1 → DIV128
  SPSR = SPSR & 0b11111110;   // SPI2X=0

  // Print actual register so we can verify
  Serial.print("SPCR: ");
  Serial.println(SPCR, BIN);
  Serial.print("SPSR: ");
  Serial.println(SPSR, BIN);

  Serial.println("Master Initialized.");
}

void loop() {
  // 1. Select the Slave device
  digitalWrite(slaveSelectPin, LOW);
  
  // 2. Send the data byte and capture any incoming response
  byte response = SPI.transfer(counter);
  
  // 3. Deselect the Slave device
  digitalWrite(slaveSelectPin, HIGH);
  
  // Print status to Serial Monitor
  Serial.print("Sent: ");
  Serial.println(counter);
  
  // Increment counter
  counter++;
  
  delay(100); // Wait 1 second before sending the next byte
}