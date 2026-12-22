# Descriptions · Opisy

Ready-to-use texts about HomeMesh for app catalogues, forums, package
listings and social media, in English and Polish, from one line to a full
feature list.

Gotowe teksty o HomeMesh do katalogów aplikacji, forów, list pakietów i
mediów społecznościowych, po angielsku i po polsku: od jednej linijki do
pełnej listy funkcji.

- Repository: https://github.com/MikolajQ/homemesh
- AUR: https://aur.archlinux.org/packages/homemesh (release), https://aur.archlinux.org/packages/homemesh-git (development)
- Interface: English and Polish
- Screenshots: `docs/screenshots/en/` and `docs/screenshots/pl/` (light and dark)
- License: MIT

---

## English

### Name and tagline

**HomeMesh**: the home folders of your computers in any file manager.

### One line (up to 100 characters)

Open your other computers' home folders in any Linux file manager; pair them with a code.

### Short (up to 300 characters)

HomeMesh puts the home folders of all your Linux computers in your file
manager's sidebar and marks the ones that are off. Pair two computers once
with a six-digit code, like Bluetooth, and browse and edit files across
them, at home or through a VPN. Plain SSH/SFTP underneath, GTK 4.

### Paragraph

HomeMesh makes the home folders of all your Linux computers appear in the
sidebar of Nautilus, Dolphin, Thunar, Nemo or Caja. Turn sharing on, open
HomeMesh on the other computer, click Connect and check that both screens
show the same six-digit code: that is the whole setup. A new computer only
has to be paired with one member of the group to know all of them, and a
computer that is off is marked “(off)”, so you see it before you click. At
home the files travel over the local network; away from home, through a VPN,
with the same bookmarks: one you already use, or Tailscale, which HomeMesh
sets up at a click. Underneath is plain SSH/SFTP, so there is no Samba or
NFS to configure and no server to look after. You can share the whole home
folder or only chosen folders, read-write or read-only, served from a
sandbox. Whatever is missing is installed with one button.

### Features

- **Setup in three clicks**: turn on, open on the second computer, connect
  and compare a code. A bar at the top always says what to do next.
- **Pairing like Bluetooth**: computers swap SSH keys and confirm a
  six-digit code; matching codes mean nobody tampered with the exchange.
  No passwords, no addresses to type.
- **Introductions**: pair a new computer with any member and the whole group
  learns about it, even members that are never on together with that one,
  through a signed letter of introduction; removals spread the same way.
- **Invite a computer elsewhere**: a link made at home lets a computer at
  work or at your parents' join the group through your VPN, valid once and
  for a day; nobody has to confirm anything at home.
- **In your file manager**: bookmarks for GTK file managers (GVfs) and
  Dolphin (KIO); a click mounts, optionally at login.
- **Shows what is off**: a computer that is off is called “(off) laptop” in
  the sidebar until it comes back. One packet a minute, nothing broadcast.
- **Choose what to share**: the whole home folder, or chosen folders, each
  read-write or read-only, served by sftp-server in a bubblewrap sandbox
  with no shell and no access to anything else.
- **A terminal on the other computer**: one click logs in to it in your own
  terminal program, in a window tinted with that computer's own color and
  titled “[Remote: name] …”, so it is not taken for a local one. On by
  default with the whole home folder, under a red warning with *Turn off*
  right in the window.
- **Names of your own**: call a computer “Anna's laptop” in the window and on
  its bookmark in the file manager, on this computer only.
- **Each computer its own rights**: let one computer do less than the others
  (no files, no terminal, not this screen, no messages from it), each on or
  off by itself; it hides what it may not do.
- **A message across the screen**: your text in large letters across the
  whole screen of another computer, for seconds or until someone clicks;
  “from laptop” underneath if you like. Waits while that screen is locked.
- **A look at the screen**: a live view of another computer's screen,
  picture by picture and only when something changed, fitted to the network;
  a notification there says who is looking, and each computer can turn it
  off. A screen that is off can be woken. Works on X11, wlroots compositors, KDE Plasma and GNOME.
- **Away from home**: sets up Tailscale with one click (install, service and
  login, no commands, with or without systemd) and also works with NetBird,
  ZeroTier, Yggdrasil, Nebula or WireGuard; each connection uses the local
  network when it can and the VPN otherwise.
- **Copes with a shaky network**: where the local network keeps losing the way
  between two computers, connections go through the VPN first and survive it;
  the window says what helps.
- **Nothing to type**: when a package is missing, one button installs it with
  the distribution's own package manager (pacman, apt, dnf, zypper, xbps or
  apk), and “Fix” repairs what stops other computers from finding this one.
- **Light and universal**: GTK 4 without libadwaita, fits any desktop; no
  system daemon (the system's sshd serves the files, and one small process in
  your session marks the computers that are off); works with systemd, OpenRC,
  runit, s6 or dinit; ufw and firewalld handled.
- **Terminal too**: `homemesh status`, `pair`, `invite`, `share`, `remove`… for
  computers without a screen.
- **Careful with your system**: its own SSH key and config file; never
  touches your keys or lines it did not write; turning sharing off restores
  the previous settings.

### For technical audiences

HomeMesh is a small Python/GTK 4 app around OpenSSH. Pairing uses a
commit-then-reveal exchange like Bluetooth's numeric comparison, so a
man in the middle has a one-in-a-million chance of matching codes. Keys are
written with `from=` limited to private addresses and the peer's VPN
addresses and `restrict` (no forwarding), plus `pty` when commands are
allowed or a forced `homemesh gate` (SFTP and syncing only) when they are
not. A computer allowed less than the others goes through `homemesh gate
ID`, which answers each request by whose key it is, and both sides tell
each other what they grant whenever they sync; host keys are pinned with
`HostKeyAlias`. Members gossip their
cards (keys, home folder, VPN addresses) over `ssh … homemesh sync-serve`,
with newest-wins merging and dated tombstones. Away from home, a
`Match originalhost … !exec` block falls back to the VPN address when a
quick local check fails (about 40 ms at home; away it gives up after about
a second). Where the local network broke twice in three days (the peer
answers only through the VPN, then locally again), the VPN is tried first.
Presence is a unicast UDP ping a minute between paired computers,
answered to them only; a session process keeps the “(off)” marks in the GTK
bookmarks and KDE's places and ends with the Wayland or X11 display. A root
helper behind polkit configures sshd (keys only), the firewall and mDNS, and
installs missing packages. An invitation carries a random 128-bit key;
instead of the code, both sides prove they know it with an HMAC over the
whole exchange, so the key never travels. 318 tests, including simulated
computers with private sshd instances.

### Keywords

linux, file sharing, home folder, LAN, SSH, SFTP, GVfs, KIO, Nautilus,
Dolphin, Thunar, GTK 4, Tailscale, VPN, Samba alternative, NFS alternative,
Arch Linux, AUR, polkit, bubblewrap

### Category suggestions

Network · File sharing · Utilities · System tools

---

## Polski

### Nazwa i hasło

**HomeMesh**: katalogi domowe twoich komputerów w każdym menedżerze plików.

### Jedna linijka (do 100 znaków)

Katalogi domowe twoich komputerów w menedżerze plików Linuksa; łączysz je kodem.

### Krótko (do 300 znaków)

HomeMesh umieszcza katalogi domowe wszystkich twoich komputerów z Linuksem
w panelu bocznym menedżera plików i oznacza wyłączone. Połącz dwa komputery
raz sześciocyfrowym kodem, jak Bluetooth, i przeglądaj oraz edytuj pliki
między nimi, w domu albo przez VPN. Pod spodem SSH/SFTP, GTK 4.

### Akapit

HomeMesh sprawia, że katalogi domowe wszystkich twoich komputerów z Linuksem
pojawiają się w panelu bocznym Nautilusa, Dolphina, Thunara, Nemo albo Caja.
Włączasz udostępnianie, otwierasz HomeMesh na drugim komputerze, klikasz
„Połącz” i sprawdzasz, czy oba ekrany pokazują ten sam sześciocyfrowy kod:
to cała konfiguracja. Nowy komputer wystarczy połączyć z jednym członkiem
grupy, a pozna wszystkich; wyłączony ma dopisek „(off)”, więc widać to przed
kliknięciem. W domu pliki płyną przez sieć lokalną, poza domem przez VPN, z
tymi samymi zakładkami: ten, którego już używasz, albo Tailscale, który
HomeMesh ustawia jednym kliknięciem. Pod spodem działa zwykłe SSH/SFTP, więc
nie trzeba konfigurować Samby ani NFS ani utrzymywać serwera. Możesz
udostępnić cały katalog domowy albo tylko wybrane foldery, do zapisu lub tylko
do odczytu, podawane z piaskownicy. Czego brakuje, instaluje jeden przycisk.

### Funkcje

- **Konfiguracja w trzech kliknięciach**: włącz, otwórz na drugim
  komputerze, połącz i porównaj kod. Pasek u góry zawsze podpowiada następny
  krok.
- **Parowanie jak Bluetooth**: komputery wymieniają klucze SSH i potwierdzają
  sześciocyfrowy kod; zgodne kody oznaczają, że nikt nie podmienił danych.
  Bez haseł i bez wpisywania adresów.
- **Przedstawianie**: nowy komputer połączony z dowolnym członkiem grupy staje
  się znany całej grupie, także członkom, którzy nigdy nie są włączeni razem z
  tamtym, dzięki podpisanemu listowi polecającemu; usunięcia rozchodzą się tak
  samo.
- **Zaproszenie dla komputera gdzie indziej**: link zrobiony w domu pozwala
  komputerowi w pracy albo u rodziców dołączyć do grupy przez twój VPN; działa
  raz i przez dobę, a w domu nikt nie musi niczego potwierdzać.
- **W twoim menedżerze plików**: zakładki dla menedżerów GTK (GVfs) i
  Dolphina (KIO); kliknięcie montuje, opcjonalnie po zalogowaniu.
- **Widać, co jest wyłączone**: wyłączony komputer nazywa się w panelu
  „(off) laptop”, dopóki nie wróci. Jeden pakiet na minutę, bez rozgłaszania.
- **Wybierasz, co udostępniasz**: cały katalog domowy albo wybrane foldery,
  każdy do zapisu lub tylko do odczytu, podawane przez sftp-server w
  piaskownicy bubblewrap, bez powłoki i bez dostępu do czegokolwiek innego.
- **Terminal na drugim komputerze**: jedno kliknięcie loguje do niego w twoim
  programie terminala, w oknie zabarwionym kolorem tamtego komputera i z
  tytułem „[Zdalny: nazwa] …”, żeby nie wziąć go za lokalne. Domyślnie
  włączony przy całym katalogu domowym, pod czerwonym ostrzeżeniem z
  przyciskiem *Wyłącz* w oknie.
- **Własne nazwy**: nazwij komputer „Laptop Ani” w oknie i na jego zakładce w
  menedżerze plików, tylko na tym komputerze.
- **Każdy komputer z osobnymi uprawnieniami**: pozwól jednemu komputerowi mniej
  niż pozostałym (bez plików, bez terminala, bez tego ekranu, bez komunikatów
  od niego), każde włączane osobno; on chowa to, czego mu nie wolno.
- **Komunikat na cały ekran**: twój tekst dużymi literami na całym ekranie
  drugiego komputera, przez kilka sekund albo aż ktoś kliknie; pod spodem,
  jeśli chcesz, „od laptop”. Czeka, gdy tamten ekran jest zablokowany.
- **Podgląd ekranu**: ekran drugiego komputera na żywo, obraz po obrazie i
  tylko po zmianie, dopasowany do sieci; powiadomienie tam mówi, kto ogląda,
  a każdy komputer może to wyłączyć. Zgaszony ekran można wybudzić. Działa w X11, kompozytorach wlroots, KDE
  Plasma i GNOME.
- **Poza domem**: ustawia Tailscale jednym kliknięciem (instalacja, usługa i
  logowanie, bez poleceń, z systemd i bez niego), działa też z NetBird,
  ZeroTier, Yggdrasil, Nebula albo WireGuard; każde połączenie idzie przez
  sieć lokalną, gdy się da, a w przeciwnym razie przez VPN.
- **Radzi sobie z niestabilną siecią**: gdy sieć lokalna gubi drogę między
  dwoma komputerami, połączenia idą najpierw przez VPN i to przeżywają, a okno
  podpowiada, co pomaga.
- **Bez wpisywania poleceń**: brakujący pakiet instaluje jeden przycisk,
  menedżerem pakietów twojej dystrybucji (pacman, apt, dnf, zypper, xbps albo
  apk), a „Napraw” usuwa to, przez co inne komputery nie widzą tego.
- **Lekki i uniwersalny**: GTK 4 bez libadwaita, pasuje do każdego pulpitu;
  bez demona w systemie (pliki podaje systemowy sshd, a jeden mały proces w
  twojej sesji oznacza wyłączone komputery); działa z systemd, OpenRC, runit,
  s6 i dinit; obsługuje ufw i firewalld.
- **Także w terminalu**: `homemesh status`, `pair`, `invite`, `share`, `remove`… dla
  komputerów bez ekranu.
- **Ostrożny z systemem**: własny klucz SSH i własny plik konfiguracji; nie
  rusza twoich kluczy ani linii, których sam nie dopisał; wyłączenie
  udostępniania przywraca poprzednie ustawienia.

### Dla technicznych odbiorców

HomeMesh to mała aplikacja w Pythonie i GTK 4 wokół OpenSSH. Parowanie
korzysta z wymiany „zobowiąż się, potem ujawnij”, jak porównanie liczb w
Bluetooth, więc atakujący pośrodku ma jedną szansę na milion na zgodne kody.
Klucze trafiają do authorized_keys z `from=` ograniczonym do adresów
prywatnych i adresów VPN danego komputera oraz z `restrict` (bez
przekierowań), do tego `pty`, gdy polecenia są dozwolone, albo wymuszone
`homemesh gate` (tylko SFTP i synchronizacja), gdy nie są. Komputer z
mniejszymi uprawnieniami niż pozostałe idzie przez `homemesh gate ID`, które
rozpatruje każde żądanie według tego, czyj to klucz, a obie strony mówią sobie
przy każdym uzgadnianiu, na co pozwalają; klucze hostów są przypięte przez
`HostKeyAlias`. Członkowie wymieniają się kartami (klucze, katalog domowy,
adresy VPN) przez `ssh … homemesh sync-serve`; wygrywa nowsza karta, a
usunięcia zostawiają datowane ślady. Poza domem blok
`Match originalhost … !exec` przełącza na adres VPN, gdy szybkie sprawdzenie
sieci lokalnej się nie powiedzie (w domu około 40 ms; poza domem rezygnuje po
mniej więcej sekundzie). Gdy sieć lokalna zerwała się dwa razy w ciągu trzech
dni (komputer odpowiada tylko przez VPN, a potem znowu lokalnie), SSH próbuje
najpierw VPN-u. Obecność to jedno zapytanie UDP na minutę, wprost na
adres połączonego komputera; odpowiedź dostają tylko połączone. Proces w sesji
utrzymuje dopiski „(off)” w zakładkach GTK i miejscach KDE i kończy się razem z
Waylandem albo X11. Pomocnik z uprawnieniami roota za polkit ustawia sshd
(tylko klucze), zaporę i mDNS oraz instaluje brakujące pakiety. Zaproszenie
niesie losowy klucz 128-bitowy; zamiast kodu obie strony udowadniają, że go
znają, HMAC-iem z całej wymiany, więc klucz nigdy nie podróżuje. 318 testów, w
tym symulowane komputery z prywatnymi instancjami sshd.

### Słowa kluczowe

linux, udostępnianie plików, katalog domowy, sieć lokalna, LAN, SSH, SFTP,
GVfs, KIO, Nautilus, Dolphin, Thunar, GTK 4, Tailscale, VPN, alternatywa dla
Samby, alternatywa dla NFS, Arch Linux, AUR, polkit, bubblewrap

### Proponowane kategorie

Sieć · Udostępnianie plików · Narzędzia · Narzędzia systemowe
