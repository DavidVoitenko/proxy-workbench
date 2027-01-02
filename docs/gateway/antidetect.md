# Proxies for an antidetect browser

[Русский](antidetect.ru.md)

Workbench prepares a proxy list for AdsPower, Dolphin{anty}, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin and Kameleo. You can save a file for the import window. AdsPower, Dolphin{anty}, Undetectable, Octo Browser and MoreLogin also accept the proxies through their API.

## In the app

The button **To an antidetect browser** is in three places:

- **Results**, next to the downloads and in the bar of selected addresses;
- **Sources → My proxies**, after you select rows;
- **Rotating Gateway → Group ports**. These ports work only on this computer while Workbench is open.

1. Choose the browser and press **Preview**. Rows that do not fit are shown with the reason.
2. Press **Save file** and open it in the import window of the browser. The app says which proxy type (and field order, if the browser asks for one) to choose there. If the browser takes only a few lines at a time, you get several files.

A file with logins holds the passwords as plain text. In the app **Write logins and passwords to the file** is on by default and asks before saving; in the command line logins are left out unless you pass `--with-passwords`.

### Through the API

Open **Add through the browser’s API**. If the browser asks for an API key (always for Dolphin{anty} and Octo Browser, optional for AdsPower and MoreLogin; Undetectable does not use one), copy it from the browser’s settings; Workbench uses it once and does not save it. Press **Check what will be added**, then **Add to the browser** (it appears when there is at least one new proxy to add). Nothing in the browser is replaced or deleted. If the list changed after the check, check again.

Dolphin{anty} and Octo Browser store the proxies and their passwords on the company's server. The app tells you before sending.

## From the command line

```sh
proxy-workbench antidetect browsers
proxy-workbench antidetect file --browser adspower --input own.txt --with-passwords --output adspower.txt
proxy-workbench antidetect file --browser octo --results --data ./my-run --output octo.txt
proxy-workbench antidetect send --browser adspower --input own.txt --key-stdin < key.txt
```

`send` without `--confirm` only shows the change and prints a code. Repeat the same command with `--confirm CODE` to carry it out. `--profile ID` also gives a proxy to a free browser profile, in the order of the rows. If the browser shows another port of its local API, give it as `--address 28425`. `--via PROXY` reaches a cloud API through a proxy.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
