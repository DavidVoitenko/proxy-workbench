---
layout: guide
lang: hi
title: "दोस्त के साथ Minecraft खेलें"
description: "कंप्यूटर चालू रखें। HOST की जगह बाहर से पहुँचने योग्य पता डालें। पूर्वावलोकन कोई पोर्ट नहीं खोलता। CGNAT पर रिले की ज़रूरत पड़ सकती है।"
entrance: open
order: 34.5
---

# दोस्त के साथ Minecraft खेलें

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

कंप्यूटर चालू रखें। HOST की जगह बाहर से पहुँचने योग्य पता डालें। पूर्वावलोकन कोई पोर्ट नहीं खोलता। CGNAT पर रिले की ज़रूरत पड़ सकती है।

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

उसी कंप्यूटर पर दो मिनट के अंदर CODE की जगह पुष्टि कोड डालें। दूसरी कमांड जब इनपुट की प्रतीक्षा करे तब एक बार वाला निमंत्रण डालें।

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

सिर्फ़ क्लाइंट प्रोफ़ाइल निजी तौर पर दूसरे डिवाइस पर भेजें। अगली प्रोफ़ाइल घर पर लागू करें। दोनों तरफ़ WireGuard और फ़ायरवॉल सेट करें। सीधा कनेक्शन VPN के बाहर जाता है।

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

टनल बंद करें। PEER_ID की जगह डिवाइस आईडी डालें। पहुँच रद्द होने या समय खत्म होने पर घर पर नई प्रोफ़ाइल लागू करें।

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft सर्वर VPN या प्रॉक्सी मना करता है](minecraft.hi.md) · [यात्रा में घर का इंटरनेट](home-exit.hi.md)

कुछ काम नहीं कर रहा? AI से पूछें या [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर प्रोजेक्ट को लिखें।
