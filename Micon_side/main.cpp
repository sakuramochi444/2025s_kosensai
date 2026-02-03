#include <M5StickCPlus2.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>

// Config: BLE
#define DEVICE_NAME "SwordController"
#define SERVICE_UUID        "4fafc201-1fb5-459e-8fcc-c5c9c331914b"
#define CHARACTERISTIC_UUID "beb5483e-36e1-4688-b7f5-ea07361b26a8"

// Params: Motion Sensing
const float SWING_THRESHOLD = 3.0f;
const uint32_t COOLDOWN_MS = 500;

BLECharacteristic *pCharacteristic;
bool isConnected = false;
uint32_t lastSwingTime = 0;

class ServerCallbacks: public BLEServerCallbacks {
    void onConnect(BLEServer* pServer) {
        isConnected = true;
        StickCP2.Display.fillRect(0, 110, 240, 20, BLACK);
        StickCP2.Display.setCursor(0, 110);
        StickCP2.Display.print("Status: Connected");
    }

    void onDisconnect(BLEServer* pServer) {
        isConnected = false;
        StickCP2.Display.fillRect(0, 110, 240, 20, BLACK);
        StickCP2.Display.setCursor(0, 110);
        StickCP2.Display.print("Status: Wait...");
        pServer->getAdvertising()->start();
    }
};

void setup() {
    auto cfg = M5.config();
    StickCP2.begin(cfg);
    StickCP2.Imu.begin();

    // UI Setup
    StickCP2.Display.setRotation(1);
    StickCP2.Display.fillScreen(BLACK);
    StickCP2.Display.setTextSize(2);
    StickCP2.Display.println("BLE Sword");

    // BLE Init
    BLEDevice::init(DEVICE_NAME);
    BLEServer *pServer = BLEDevice::createServer();
    pServer->setCallbacks(new ServerCallbacks());

    BLEService *pService = pServer->createService(SERVICE_UUID);
    pCharacteristic = pService->createCharacteristic(
                        CHARACTERISTIC_UUID,
                        BLECharacteristic::PROPERTY_READ |
                        BLECharacteristic::PROPERTY_NOTIFY
                      );
    pCharacteristic->addDescriptor(new BLE2902());
    pService->start();

    BLEAdvertising *pAdvertising = BLEDevice::getAdvertising();
    pAdvertising->addServiceUUID(SERVICE_UUID);
    pAdvertising->start();
}

void loop() {
    StickCP2.update();

    if (StickCP2.BtnA.wasPressed()) ESP.restart();

    if (!isConnected) return;

    uint32_t now = millis();
    if (now - lastSwingTime < COOLDOWN_MS) {
        StickCP2.Display.setTextColor(CYAN, BLACK);
        StickCP2.Display.setCursor(0, 80);
        StickCP2.Display.print("Status: Cooldown");
        return;
    }

    // Motion Detection
    float ax, ay, az;
    StickCP2.Imu.getAccel(&ax, &ay, &az);
    float acc_mag = sqrtf(ax*ax + ay*ay + az*az);

    StickCP2.Display.setTextColor(WHITE, BLACK);
    StickCP2.Display.setCursor(0, 40);
    StickCP2.Display.printf("Power: %.2f  ", acc_mag);
    StickCP2.Display.setCursor(0, 80);
    StickCP2.Display.print("Status: Ready   ");

    if (acc_mag > SWING_THRESHOLD) {
        pCharacteristic->setValue("s");
        pCharacteristic->notify();
        
        StickCP2.Display.setTextColor(YELLOW, BLACK);
        StickCP2.Display.setCursor(0, 80);
        StickCP2.Display.print("SWING!!         ");
        lastSwingTime = now;
    }
    
    delay(10);
}