# Take the pictures again

[Русский](pictures.ru.md)

The website, the guides and the README show the program and the phone app in the language of the reader, in all 24 languages. One command takes every picture again after the app has changed.

## The command

```sh
python packaging/take_pictures.py --start
```

It needs the right to push to the repository, and [GitHub CLI](https://cli.github.com/) where you are signed in. Commit your changes first. The command sends this commit to the branch `ci/pictures`, where four machines of GitHub take the pictures: an emulator for the phone, then three Macs for the program. After about forty minutes the pictures are in `docs/`, together with what follows from them:

- small copies for phones and slow networks
- the list of sizes, so that the text does not jump while a picture loads
- links in the translated guides to the picture of their own language
- the README in all languages

Look at the pictures, then commit them. Nothing is committed for you. If the connection breaks while you wait, go on with the number of the run:

```sh
python packaging/take_pictures.py --run NUMBER
```

`python packaging/take_pictures.py --check` names every picture that is missing, too heavy or in another language than its page. The tests ask the same.

## What is in the pictures

Everything in them is invented: servers, addresses, countries and speeds. The program shows its [demo](https://proxyworkbench.com/demo.html), and the phone has no network at all. So no server is asked, and nobody’s address can get into a picture. The clock of the page stands still, and the same program gives the same picture again.

## Change or add a picture

| What | Where |
| --- | --- |
| Pictures of the guides | `packaging/readme/demo/pictures.py`: one function for the way to each picture |
| Large pictures of the README and screens of the front page | `packaging/readme/demo/scenes.py` |
| The phone: its states and the invented data | `native/android-vpn/tests/pictures/`: `Show.java` and `Invented.java` |
| The phone: sizes and the short film | `packaging/readme/demo/phone.py` |

To try one picture on your computer, install Google Chrome, Playwright and Pillow:

```sh
python packaging/readme/demo/build.py
python packaging/readme/demo/pictures.py speed-check --languages ar ja
```

## If a run fails

Open the run on GitHub. A picture that did not come has its name and its language in the last lines. The usual cause is a button that the app no longer has: change its way in `pictures.py` or `scenes.py`. For the phone, look at the file `raw-screens` of the run.
