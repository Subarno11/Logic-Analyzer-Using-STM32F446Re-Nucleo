import serial

ser = serial.Serial(
    port='COM3',
    baudrate=115200,
    timeout=1
)

print("Waiting for frames...")

while True:

    byte = ser.read(1)

    if byte == b'\xAA':

        data = ser.read(1000)

        print("Frame Received")
        print(list(data[:20]))