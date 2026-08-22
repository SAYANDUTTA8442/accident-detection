#include <WiFi.h>
#include <WebServer.h>
#include <WiFiClientSecure.h>
#include <UniversalTelegramBot.h>

// =====================================================
// WIFI
// =====================================================

const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// =====================================================
// TELEGRAM
// =====================================================

const char* BOT_TOKEN = "YOUR_NEW_BOT_TOKEN";
const char* CHAT_ID = "YOUR_CHAT_ID";

// =====================================================
// LOCATION
// =====================================================

const char* LOCATION_LATITUDE = "23.9395348";
const char* LOCATION_LONGITUDE = "88.2535131";

const char* GOOGLE_MAPS_URL =
  "https://www.google.com/maps?q=23.9395348,88.2535131";

// =====================================================
// UNO -> ESP32
// =====================================================

// UNO D11 -> voltage divider -> ESP32 GPIO13
// UNO GND -> ESP32 GND (common ground required)
#define UNO_RX_PIN 13

HardwareSerial UNO_Serial(2);

// =====================================================
// WEB SERVER
// =====================================================

WebServer server(80);

// =====================================================
// TELEGRAM
// =====================================================

WiFiClientSecure securedClient;

UniversalTelegramBot bot(
  BOT_TOKEN,
  securedClient
);

// =====================================================
// VARIABLES
// =====================================================

String receivedData = "";

bool accidentActive = false;
bool telegramAlertSent = false;

unsigned long lastWiFiCheck = 0;

const unsigned long WIFI_CHECK_INTERVAL = 10000;

// =====================================================
// WIFI
// =====================================================

void connectWiFi() {

  if (WiFi.status() == WL_CONNECTED) {
    return;
  }

  Serial.println();
  Serial.println("==============================");
  Serial.println("CONNECTING TO WIFI");
  Serial.println("==============================");

  WiFi.mode(WIFI_STA);

  WiFi.begin(
    WIFI_SSID,
    WIFI_PASSWORD
  );

  int attempts = 0;

  while (
    WiFi.status() != WL_CONNECTED &&
    attempts < 30
  ) {

    delay(500);

    Serial.print(".");

    attempts++;
  }

  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {

    Serial.println("WiFi connected.");

    Serial.print("ESP32 IP: ");
    Serial.println(WiFi.localIP());

  } else {

    Serial.println("WiFi connection failed.");
  }
}

// =====================================================
// TELEGRAM
// =====================================================

bool sendTelegramAlert() {

  if (WiFi.status() != WL_CONNECTED) {

    Serial.println("WiFi unavailable.");

    return false;
  }

  String message = "";

  message += "ACCIDENT ALERT\n\n";

  message += "Possible accident detected.\n\n";

  message += "The vibration sensor detected ";
  message += "a sudden jerk or impact.\n\n";

  message += "The 10-second cancellation period ";
  message += "expired without cancellation.\n\n";

  message += "ACCIDENT LOCATION\n\n";

  message += "Latitude: ";
  message += LOCATION_LATITUDE;

  message += "\n";

  message += "Longitude: ";
  message += LOCATION_LONGITUDE;

  message += "\n\n";

  message += "Google Maps:\n";
  message += GOOGLE_MAPS_URL;

  message += "\n\n";

  message += "Please check the person immediately.";

  Serial.println();
  Serial.println("Sending Telegram alert...");

  bool result = bot.sendMessage(
    CHAT_ID,
    message,
    ""
  );

  if (result) {

    Serial.println(
      "Telegram alert sent successfully."
    );

    return true;

  } else {

    Serial.println(
      "Telegram alert failed."
    );

    return false;
  }
}

// =====================================================
// ACCIDENT
// =====================================================

void handleAccident() {

  if (accidentActive) {

    Serial.println(
      "Accident already active."
    );

    return;
  }

  accidentActive = true;

  Serial.println();
  Serial.println("==============================");
  Serial.println("ACCIDENT RECEIVED FROM UNO");
  Serial.println("==============================");

  if (!telegramAlertSent) {

    if (WiFi.status() != WL_CONNECTED) {

      connectWiFi();
    }

    if (WiFi.status() == WL_CONNECTED) {

      if (sendTelegramAlert()) {

        telegramAlertSent = true;
      }
    }
  }

  Serial.println(
    "ACCIDENT PROCESS COMPLETED."
  );
}

// =====================================================
// CLEAR
// =====================================================

void handleClear() {

  Serial.println();
  Serial.println("CLEAR RECEIVED FROM UNO");

  accidentActive = false;

  telegramAlertSent = false;

  Serial.println(
    "System returned to normal."
  );
}

// =====================================================
// APP STATUS API
// =====================================================

void handleStatus() {

  String json = "{";

  json += "\"accident\":";
  json += accidentActive ? "true" : "false";

  json += ",";

  json += "\"telegram\":";
  json += telegramAlertSent ? "true" : "false";

  json += ",";

  json += "\"wifi\":";
  json +=
    (WiFi.status() == WL_CONNECTED)
    ? "true"
    : "false";

  json += ",";

  json += "\"latitude\":\"";
  json += LOCATION_LATITUDE;
  json += "\"";

  json += ",";

  json += "\"longitude\":\"";
  json += LOCATION_LONGITUDE;
  json += "\"";

  json += ",";

  json += "\"maps\":\"";
  json += GOOGLE_MAPS_URL;
  json += "\"";

  json += "}";

  server.send(
    200,
    "application/json",
    json
  );
}

// =====================================================
// WEBPAGE
// =====================================================

void handleRoot() {

  String page = "";

  page += "<!DOCTYPE html>";
  page += "<html>";
  page += "<head>";

  page +=
    "<meta name='viewport' "
    "content='width=device-width,initial-scale=1'>";

  page +=
    "<meta http-equiv='refresh' content='2'>";

  page +=
    "<title>Smart Accident System</title>";

  page += "<style>";

  page +=
    "body{"
    "font-family:Arial;"
    "background:#111;"
    "color:white;"
    "text-align:center;"
    "padding:20px;"
    "}";

  page +=
    ".box{"
    "max-width:500px;"
    "margin:auto;"
    "background:#222;"
    "padding:25px;"
    "border-radius:15px;"
    "}";

  page +=
    ".item{"
    "background:#333;"
    "padding:15px;"
    "margin:10px;"
    "border-radius:10px;"
    "}";

  page +=
    ".normal{color:#00ff66;}";

  page +=
    ".danger{color:#ff3333;}";

  page +=
    ".map{"
    "display:inline-block;"
    "padding:12px 20px;"
    "background:#4285F4;"
    "color:white;"
    "text-decoration:none;"
    "border-radius:8px;"
    "}";

  page += "</style>";
  page += "</head>";
  page += "<body>";

  page += "<div class='box'>";

  page +=
    "<h1>SMART ACCIDENT SYSTEM</h1>";

  if (accidentActive) {

    page +=
      "<h2 class='danger'>"
      "ACCIDENT DETECTED"
      "</h2>";

  } else {

    page +=
      "<h2 class='normal'>"
      "SYSTEM NORMAL"
      "</h2>";
  }

  page += "<div class='item'>";

  page += "<b>WIFI</b><br>";

  if (WiFi.status() == WL_CONNECTED) {

    page +=
      "<span class='normal'>CONNECTED</span>";

  } else {

    page +=
      "<span class='danger'>DISCONNECTED</span>";
  }

  page += "</div>";

  page += "<div class='item'>";

  page += "<b>ESP32 IP</b><br>";

  page += WiFi.localIP();

  page += "</div>";

  page += "<div class='item'>";

  page += "<b>ACCIDENT STATUS</b><br>";

  if (accidentActive) {

    page +=
      "<span class='danger'>ACCIDENT</span>";

  } else {

    page +=
      "<span class='normal'>NORMAL</span>";
  }

  page += "</div>";

  page += "<div class='item'>";

  page += "<b>TELEGRAM</b><br>";

  if (telegramAlertSent) {

    page +=
      "<span class='danger'>ALERT SENT</span>";

  } else {

    page +=
      "<span class='normal'>READY</span>";
  }

  page += "</div>";

  page += "<div class='item'>";

  page += "<h3>ACCIDENT LOCATION</h3>";

  page += "Latitude: ";
  page += LOCATION_LATITUDE;

  page += "<br>";

  page += "Longitude: ";
  page += LOCATION_LONGITUDE;

  page += "<br><br>";

  page +=
    "<a class='map' href='";

  page += GOOGLE_MAPS_URL;

  page +=
    "' target='_blank'>"
    "VIEW LOCATION"
    "</a>";

  page += "</div>";

  page +=
    "<p>WiFi communication active</p>";

  page += "</div>";

  page += "</body>";
  page += "</html>";

  server.send(
    200,
    "text/html",
    page
  );
}

// =====================================================
// SETUP
// =====================================================

void setup() {

  Serial.begin(115200);

  UNO_Serial.begin(
    9600,
    SERIAL_8N1,
    UNO_RX_PIN,
    -1
  );

  securedClient.setInsecure();

  Serial.println();
  Serial.println("==============================");
  Serial.println("SMART ACCIDENT SYSTEM");
  Serial.println("ESP32 STARTING");
  Serial.println("==============================");

  connectWiFi();

  server.on(
    "/",
    handleRoot
  );

  server.on(
    "/status",
    handleStatus
  );

  server.begin();

  Serial.println(
    "Web server started."
  );

  if (WiFi.status() == WL_CONNECTED) {

    Serial.print(
      "Open http://"
    );

    Serial.println(
      WiFi.localIP()
    );

    Serial.println();
    Serial.println(
      "Android app can connect using this IP."
    );
  }

  Serial.println();
  Serial.println(
    "Waiting for UNO..."
  );
}

// =====================================================
// LOOP
// =====================================================

void loop() {

  server.handleClient();

  // -----------------------------------------------
  // RECEIVE UNO DATA
  // -----------------------------------------------

  while (UNO_Serial.available()) {

    char c = UNO_Serial.read();

    if (c == '\n') {

      receivedData.trim();

      if (receivedData.length() > 0) {

        Serial.print(
          "UNO -> ESP32: "
        );

        Serial.println(
          receivedData
        );

        if (
          receivedData == "ACCIDENT"
        ) {

          handleAccident();

        }

        else if (
          receivedData == "CLEAR"
        ) {

          handleClear();
        }
      }

      receivedData = "";

    } else {

      if (receivedData.length() < 50) {

        receivedData += c;

      } else {

        receivedData = "";
      }
    }
  }

  // -----------------------------------------------
  // WIFI MONITOR
  // -----------------------------------------------

  if (
    millis() - lastWiFiCheck >=
    WIFI_CHECK_INTERVAL
  ) {

    lastWiFiCheck = millis();

    if (
      WiFi.status() != WL_CONNECTED
    ) {

      Serial.println(
        "WiFi disconnected."
      );

      connectWiFi();
    }
  }

  delay(10);
}
