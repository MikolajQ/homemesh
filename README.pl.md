# HomeMesh

[English](README.md) · **Polski**

Katalogi domowe wszystkich twoich komputerów, prosto w menedżerze plików.
Połącz dwa komputery raz, sześciocyfrowym kodem, jak urządzenia Bluetooth, a
każdy pojawi się w panelu bocznym Nautilusa, Dolphina, Thunara, Nemo albo
Caja. Klikasz i przeglądasz, kopiujesz i edytujesz pliki na drugim komputerze.
W domu przez sieć lokalną, poza domem przez VPN, jeśli go masz.

Bez Samby, bez NFS, bez serwera do utrzymania: pod spodem działa zwykłe
SSH/SFTP, które ma każdy Linux.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/pl/overview-dark.png">
  <img alt="Okno HomeMesh: ten komputer z przełącznikiem udostępniania, co widzą inne komputery z czerwonym ostrzeżeniem, że połączone komputery mogą tu uruchamiać polecenia, i przyciskiem Wyłącz, dostęp spoza domu i zadania po zalogowaniu; połączone komputery z ich stanem, polem Podłączaj po zalogowaniu, przyciskami terminala i Otwórz oraz menu z Wyślij komunikat i Pokaż ekran; komputer w pobliżu gotowy do połączenia; w Gdzie indziej przyciski Użyj zaproszenia i Zaproś" src="docs/screenshots/pl/overview-light.png" width="544">
</picture>

## W skrócie

| | |
|---|---|
| **Trzy kliknięcia** | *Włącz* udostępnianie, otwórz HomeMesh na drugim komputerze, kliknij *Połącz* i sprawdź, czy oba ekrany pokazują ten sam kod. Pasek u góry okna zawsze podpowiada następny krok, a gdy coś jest nie tak, proponuje naprawę. |
| **Parowanie jak Bluetooth** | Komputery wymieniają klucze SSH i porównują sześciocyfrowy kod. Zgodne kody oznaczają, że nikt w sieci nie podmienił danych. Bez haseł, bez wpisywania adresów. Komputer z innego miejsca dołącza zamiast tego linkiem z zaproszeniem. |
| **Przedstawianie** | Nowy komputer wystarczy połączyć z dowolnym członkiem grupy, a pozna wszystkich; ci, których nie spotkał, dowiedzą się o nim przy najbliższym kontakcie. Członkowie, którzy nigdy nie są włączeni razem z tym, kto go połączył (choćby dwa systemy na zmianę na jednym laptopie), dostają zamiast tego jego podpisany list polecający. Usunięcie komputera rozchodzi się tak samo. |
| **Twój menedżer plików** | Połączone komputery są zakładkami w menedżerach GTK (GVfs) i w Dolphinie (KIO). Kliknięcie montuje; opcjonalnie montują się po zalogowaniu. Wyłączony komputer ma dopisek: *(off) laptop*. |
| **Wybierasz, co udostępniasz** | Cały katalog domowy albo tylko wybrane foldery, każdy do odczytu i zapisu albo tylko do odczytu. Wybrane foldery idą z piaskownicy: reszty katalogu domowego, kluczy i systemu po prostu tam nie ma. |
| **Terminal na drugim komputerze** | Przycisk terminala obok *Otwórz* loguje do tamtego komputera w twoim programie terminala, w domu albo przez VPN, w oknie zabarwionym kolorem tamtego komputera i z tytułem *[Zdalny: nazwa]*. Domyślnie włączony przy całym katalogu domowym, pod czerwonym ostrzeżeniem z przyciskiem *Wyłącz* w oknie. |
| **Komunikat na cały ekran** | *Wyślij komunikat…* w menu ⋮ komputera pokazuje twój tekst dużymi literami na całym jego ekranie, na ciemnym tle, tak długo, jak wybierzesz, albo aż ktoś kliknie. Pod spodem, jeśli chcesz, *od laptop*. |
| **Własne nazwy** | *Zmień nazwę…* w menu ⋮ komputera nadaje mu dowolną nazwę, na przykład *Laptop Ani*: w oknie i w panelu bocznym menedżera plików, tylko na tym komputerze. |
| **Każdy komputer z osobnymi uprawnieniami** | *Uprawnienia…* w tym samym menu pozwalają jednemu komputerowi mniej niż pozostałym: bez plików, bez terminala, bez tego ekranu, bez komunikatów od niego, każde włączane osobno. Ten komputer chowa to, czego mu nie wolno. |
| **Podgląd ekranu** | *Pokaż ekran…* otwiera podgląd ekranu drugiego komputera na żywo: obraz mniej więcej co sekundę, tylko gdy coś się zmieniło, mniejszy i rzadszy przy wolnej sieci. Powiadomienie na tamtym ekranie mówi, kto ogląda, a każdy komputer może to wyłączyć. |
| **Poza domem** | Jedno kliknięcie ustawia Tailscale: HomeMesh go instaluje, uruchamia i otwiera stronę logowania, bez żadnych poleceń. Masz już NetBird, ZeroTier, Yggdrasil, Nebula albo WireGuard? Wykryje je sam. Połączenie idzie przez sieć lokalną, gdy się da, a w przeciwnym razie przez VPN; zakładki zostają te same. |
| **Radzi sobie z niestabilną siecią** | Gdy sieć lokalna gubi drogę między dwoma komputerami (na przykład mesh Wi-Fi, który z opóźnieniem zauważa, że laptop się przeniósł), połączenia idą najpierw przez VPN, dopóki nie będzie spokoju przez trzy dni: w domu mniej więcej tak samo szybko, a otwarte foldery zostają otwarte. Okno o tym mówi i podpowiada, [co pomaga](docs/local-network.pl.md). |
| **Lekki** | GTK 4 bez libadwaita, więc pasuje do każdego pulpitu. Bez demona w systemie: pliki podaje systemowy `sshd`, okno jest potrzebne tylko do znajdowania i łączenia komputerów, a jeden mały proces w twojej sesji oznacza wyłączone. Działa z systemd i bez niego. |
| **Także w terminalu** | Wszystko, co robi okno, zrobi też polecenie `homemesh`, więc dołączą również komputery bez ekranu. |

## Zrzuty ekranu

<table>
<tr>
<td width="50%" valign="top">

**Parowanie**: oba komputery pokazują ten sam kod.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/pl/pair-dark.png">
  <img alt="Okno parowania z kodem 482 913 i przyciskami Nie zgadza się i Zgadza się" src="docs/screenshots/pl/pair-light.png">
</picture>

**Co widzą inne komputery**: wszystko albo wybrane foldery.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/pl/share-dark.png">
  <img alt="Okno udostępniania: cały katalog domowy (z opcją terminala) albo tylko wybrane foldery, Publiczny do odczytu i zapisu, Muzyka tylko do odczytu" src="docs/screenshots/pl/share-light.png">
</picture>

</td>
<td width="50%" valign="top">

**Poza domem**: Tailscale ustawiony jednym kliknięciem.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/pl/away-dark.png">
  <img alt="Okno dostępu spoza domu z propozycją ustawienia Tailscale" src="docs/screenshots/pl/away-light.png">
</picture>

**Komputer gdzie indziej**: link z zaproszeniem.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/pl/invite-dark.png">
  <img alt="Okno zaproszenia z linkiem homemesh:invite, przyciskiem Kopiuj, terminem ważności i przyciskami Odwołaj zaproszenie i Zamknij" src="docs/screenshots/pl/invite-light.png">
</picture>

</td>
</tr>
</table>

## Instalacja

Z AUR, najnowsze wydanie albo wersja rozwojowa:

    paru -S homemesh          # albo: yay -S homemesh
    paru -S homemesh-git

Z kopii repozytorium:

    packaging/arch/build-local.sh
    sudo pacman -U build/arch/homemesh-*.pkg.tar.zst

Wymaga `openssh`, `python-gobject`, `gtk4` i `polkit`. Opcjonalnie: `gvfs` dla
menedżerów plików GTK, `kio-extras` dla Dolphina, `bubblewrap` do udostępniania
tylko wybranych folderów, `avahi` i `nss-mdns` dla adresów `nazwa.local` w
systemach bez systemd-resolved. Gdy czegoś brakuje, HomeMesh pokazuje przycisk
*Zainstaluj brakujące pakiety* i instaluje je menedżerem pakietów twojej
dystrybucji (pacman, apt, dnf, zypper, xbps albo apk); w terminalu najpierw
pyta, albo `homemesh enable --install`.

## Jak zacząć

1. Otwórz **HomeMesh** i kliknij **Włącz**. Komputer raz zapyta o hasło
   administratora.
2. Zrób to samo na drugim komputerze w tej samej sieci. Pojawi się w sekcji
   *W pobliżu*. Okno szuka innych komputerów przez pięć minut od otwarcia;
   **Szukaj** zaczyna szukanie od nowa, wystarczy na jednym z dwóch.
3. Kliknij **Połącz**, sprawdź, czy oba ekrany pokazują ten sam kod, i
   potwierdź na obu.

Drugi komputer jest już w panelu bocznym menedżera plików. Trzeci komputer
wystarczy połączyć z którymkolwiek z dwóch. Komputer, który jest gdzie indziej,
dołącza z [zaproszeniem](#komputer-gdzie-indziej-zaproszenia).

## Poza domem

W domu komputery łączą się przez sieć lokalną. Poza domem potrzebny jest VPN,
żeby odnalazły się przez internet: dwa komputery za domowymi routerami nie
połączą się bez pośrednika z publicznym adresem, a istniejące VPN-y robią to
dobrze. HomeMesh nie ma własnego; sam wykrywa Tailscale, NetBird, ZeroTier,
Yggdrasil, Nebula i WireGuard.

Najprościej z Tailscale (darmowy do użytku domowego), a HomeMesh ustawia go
sam: w sekcji *Poza domem* włącz przełącznik, a potem kliknij **Ustaw
Tailscale**.
Po podaniu hasła administratora:
- instaluje Tailscale systemowym menedżerem pakietów (pacman, apt, dnf,
  zypper, xbps albo apk). W Debianie, Ubuntu i pochodnych, Fedorze i RHEL
  najpierw dodaje własne, podpisane źródło pakietów Tailscale, tak jak robi
  to instalator Tailscale: ich repozytoria nie mają Tailscale albo mają
  starą wersję, a tak Tailscale przychodzi razem z aktualizacjami systemu.
  Gdy pakietu nie ma wcale, bierze oficjalną statyczną wersję z
  pkgs.tailscale.com sprawdzoną sumą sha256 i włącza własne aktualizacje
  Tailscale (`tailscale set --auto-update`: podpisane wydania), bo nic
  innego by jej nie aktualizowało;
- uruchamia `tailscaled` przy starcie systemu z systemd, OpenRC, runit, s6
  albo dinit; gdy pakiet nie ma usługi dla danego systemu startowego (np. w
  Artix), zapisuje ją sam;
- robi cię operatorem Tailscale, więc logowanie i późniejsze zmiany nie
  wymagają hasła;
- otwiera stronę logowania w przeglądarce i po zalogowaniu kończy resztę.

Zrób to samo na każdym komputerze, tym samym kontem (w terminalu: `homemesh
away`). Gdy komputery są w domu, wymieniają się adresami VPN; wyłączony na
chwilę VPN nie kasuje adresu, a nowy adres sam dociera do pozostałych. Od tej
chwili każde połączenie najpierw sprawdza sieć lokalną (w domu około 40 ms; poza
domem sprawdzenie rezygnuje po mniej więcej sekundzie), a VPN-u używa tylko
wtedy, gdy drugiego komputera w niej nie ma. Komputer, który sam nie jest w tym
VPN-ie (nie ma Tailscale albo ma go wyłączonego), pomija VPN i sprawdzanie w
ogóle. Poza domem pliki płyną przez łącze internetowe domu, więc duże pliki idą
wolniej niż w domu.

Tym samym przełącznikiem wyłączysz Tailscale na tym komputerze, a okno zapyta,
jak:
- **Wyłącz** (`homemesh away off`): połączone komputery dotrą do niego wtedy
  tylko w sieci lokalnej, a jego adres VPN od razu znika z jego karty, zamiast
  zostać na niej jak przy VPN-ie wyłączonym na chwilę. Tailscale zostaje
  zainstalowany i zalogowany, więc ponowne włączenie trwa sekundę i nie
  wymaga logowania.
- **Odinstaluj…** (`homemesh away off --uninstall`): po haśle administratora
  HomeMesh wylogowuje komputer z Tailscale, zatrzymuje usługę i usuwa pakiet
  (albo wersję statyczną), dodane przez siebie źródło pakietów i definicję
  usługi oraz stan Tailscale w `/var/lib/tailscale`. Okno najpierw pokazuje,
  co zniknie. Gdy menedżer pakietów by odmówił (inny pakiet potrzebuje
  Tailscale), nic nie zostaje zatrzymane ani wylogowane.

VPN, który prowadzisz sam, zostaje włączony: wyłącz go tam, gdzie go ustawiono.

VPN pomaga także w domu, w którym [sieć lokalna się
zrywa](docs/local-network.pl.md): po drugim zerwaniu w ciągu trzech dni SSH
próbuje najpierw VPN-u.

## Komputer gdzie indziej: zaproszenia

Łączenie kodem wymaga kogoś przy obu komputerach. Dla komputera, który jest
gdzie indziej, na przykład w pracy albo u rodziców, zrób w domu zaproszenie:
*Gdzie indziej* → **Zaproś…** (`homemesh invite`). To link:

    homemesh:invite?from=desk&at=100.101.102.103&key=…

Wyślij go sobie, na przykład mailem albo komunikatorem. Na drugim komputerze
otwórz link (HomeMesh obsługuje linki `homemesh:`) albo wklej go w **Użyj
zaproszenia…** (`homemesh join LINK`) i kliknij **Dołącz**. W domu nikt nie musi
niczego potwierdzać: robi to klucz z linku. Nowy komputer jest wtedy połączony
z tym, który go zaprosił, a reszta grupy dowiaduje się o nim jak zwykle.
Powiadomienie w domu mówi, że dołączył.

Czego to wymaga:
- **Tej samej sieci VPN na obu**, na przykład Tailscale z tym samym kontem
  (*Poza domem*): zaproszenie podaje adresy VPN tego komputera i tylko tak oba
  się łączą, przy łączeniu i później. Bez VPN-u okno najpierw proponuje
  ustawienie Tailscale.
- **Włączonego komputera w domu, z otwartą sesją na Twoim koncie**, dopóki
  drugi nie dołączy. Okno można zamknąć: na zaproszony komputer czeka proces
  w Twojej sesji (watcher). Bez sesji pulpitu `homemesh invite` czeka sam.
- **HomeMesh 0.11 lub nowszego na obu.**

Zaproszenie działa raz i przez dobę; jest jedno naraz, a **Odwołaj
zaproszenie** (`homemesh invite --cancel`) kończy je wcześniej. Każdy, kto ma
link i jest w tej samej sieci VPN albo w Twojej sieci domowej, może dołączyć do
grupy, więc traktuj link jak klucz. Udostępnianie ustawione przez starszy
HomeMesh z ufw albo firewalld otwierało dla VPN-ów tylko SSH; pierwsze
zaproszenie otwiera im też porty łączenia, po haśle administratora.

## Co widzą inne komputery

- **Cały katalog domowy** (domyślnie): taki dostęp jak twoje konto, łącznie z
  ustawieniami i kluczami. Łącz tylko własne komputery.
  - **Także uruchamianie poleceń (terminal)**, domyślnie włączone: połączone
    komputery mogą tu otworzyć terminal (przycisk *Terminal* po ich stronie) i
    uruchomić dowolny program, tak jak ty. Główne okno mówi o tym na czerwono,
    z przyciskiem *Wyłącz* obok. Po wyłączeniu zostają same pliki: SFTP i
    synchronizacja grupy idą przez `homemesh gate`, wszystko inne jest
    odrzucane. To powstrzyma przypadkowe użycie, ale nie zdeterminowane, bo
    wystarczy zapis do `~/.bashrc` albo autostartu, żeby podrzucić polecenie;
    prawdziwą granicę dają wybrane foldery.
- **Tylko wybrane foldery**, każdy do odczytu i zapisu albo tylko do odczytu.
  Połączone komputery dostają wtedy wyłącznie SFTP: `sftp-server` działa w
  piaskownicy [bubblewrap](https://github.com/containers/bubblewrap), w której
  jest pusty katalog domowy z samymi wybranymi folderami. Nie ma powłoki,
  przekierowań portów, `~/.ssh` ani `/etc` poza jednowierszowym `passwd`.
  Zmiana kończy bieżące połączenia, więc działa od razu.

Przekierowania portów, agenta SSH i X11 są dla kluczy połączonych komputerów
wyłączone w każdym trybie (`restrict` w `authorized_keys`).

Przycisk *Terminal* uruchamia `ssh` z konfiguracją HomeMesh w
`xdg-terminal-exec`, jeśli jest zainstalowany, a inaczej w terminalu
ustawionym w Plasmie, w `$TERMINAL`, we własnym terminalu pulpitu albo w
jednym z popularnych (Ptyxis, Konsola GNOME, Konsole, xfce4-terminal, kitty,
foot, Alacritty, xterm…). Znika przy komputerach z wyłączonym terminalem;
HomeMesh sprzed 0.8 nie ma tego ustawienia i przy całym katalogu domowym
pozwala na polecenia.

Żeby nie wziąć go za okno tego komputera, terminal dostaje kolor tamtego:
tło zabarwia się jego własnym odcieniem (jednym z dwunastu, wynikającym z
jego identyfikatora), w jasnym terminalu jasnym, w ciemnym ciemnym. Gdy tło
terminala ma już własny, bliski odcień, używany jest przeciwny na kole
barw. Tytuł okna zaczyna się od *[Zdalny: nazwa]*, także gdy tamtejsza
powłoka ustawia własne tytuły, więc mówi o tym też pasek tytułu i pasek
zadań: ssh działa w pseudoterminalu HomeMesh, który dopisuje to na początku
każdego tytułu w drodze do okna i przywraca kolory po `reset`. Po
zakończeniu połączenia kolory wracają. Działa to przez sekwencje sterujące
z xterm (OSC 11 dla tła, OSC 0 i 2 dla tytułu), więc w każdym środowisku,
na X11 i Waylandzie, bez profili terminala; sprawdzone w Alacritty, foot,
kitty, Konsole, QTerminal, LXTerminal i xterm, a terminale oparte na VTE
(Konsola GNOME, Ptyxis, xfce4-terminal…) odczytują je tak samo jak
LXTerminal.

## Każdy komputer osobno

**Zmień nazwę…** w menu ⋮ połączonego komputera nadaje mu własną nazwę:
dowolny tekst do 60 znaków, na przykład *Laptop Ani – kuchnia*. Widać ją w
oknie, w `homemesh status` i na zakładce w panelu bocznym menedżera plików
(GTK i Dolphin), tylko na tym komputerze: w sieci komputer zachowuje swoją
nazwę, a jego adres (`sftp://laptop.local/…`) się nie zmienia. Zakładka, której
nazwę zmienisz w menedżerze plików, zachowuje twoją nazwę do następnej zmiany
tutaj. Pusta nazwa przywraca własną nazwę komputera.

**Uprawnienia…** pozwalają jednemu komputerowi mniej, niż *Co widzą inne
komputery* pozwala wszystkim:
- **Przeglądać i zmieniać pliki**: po wyłączeniu nie dostaje żadnego SFTP;
- **Uruchamiać polecenia (terminal)**: idzie w parze z plikami, bo kto
  uruchamia polecenia, i tak sięga do każdego pliku;
- **Oglądać ten ekran**;
- **Wyświetlać komunikaty na tym ekranie**: po wyłączeniu jego komunikaty są
  odrzucane.

Klucz komputera z ograniczeniami przechodzi w `authorized_keys` przez
`homemesh gate ID`, więc bramka wie, czyje to żądanie, i rozpatruje każde
osobno; polecenia, jeśli wolno, idą przez twoją powłokę logowania tak jak bez
bramki. Odebranie plików albo poleceń zamyka foldery, które ten komputer ma
otwarte, więc działa od razu (komputery bez ograniczeń mogą też musieć otworzyć
swoje ponownie: ich połączeń nie da się odróżnić). Okno wypisuje ograniczenia
pod *Co widzą inne komputery*.
Komputer, któremu wolno uruchamiać polecenia, może obejść pozostałe
ograniczenia (uruchamia programy jako ty), więc dla niego są one kwestią
dobrych obyczajów, nie murem.

Oba komputery mówią sobie przy każdym uzgadnianiu, na co pozwalają, więc drugi
chowa *Otwórz*, terminal, *Pokaż ekran…* albo *Wyślij komunikat…* i usuwa
zakładkę, dopóki nie dostaje plików. Wymaga to HomeMesh 0.13 po obu stronach;
starsza wersja zobaczy zamiast tego odmowę.

## Komunikaty i ekran

Oba są w menu ⋮ połączonego komputera, obok *Usuń z grupy…*, i działają, gdy
tamten komputer jest osiągalny i ma HomeMesh 0.9 lub nowszy.

**Wyślij komunikat…** pokazuje twój tekst na całym ekranie drugiego komputera,
białym na ciemnym tle, na każdym monitorze: przez 5, 10, 15, 30 lub 45 sekund,
minutę, pięć minut, własny czas do godziny (*Własny…*, w sekundach albo
minutach) albo aż ktoś kliknie lub naciśnie Esc. Nic więcej nie odciąga tam
uwagi: tylko liczba pozostałych sekund, mała i przygaszona w lewym dolnym
rogu, i małe *Esc* w prawym. *Pokaż, kto wysyła* dodaje pod spodem *od
laptop*. Gdy tamten ekran jest zablokowany, okno mówi o tym tutaj, a
odliczanie tam czeka na odblokowanie. W terminalu:
`homemesh message laptop "Obiad gotowy" --seconds 30`.

**Pokaż ekran…** otwiera okno z ekranem drugiego komputera. To obrazy, nie
wideo: okno prosi o jeden obraz naraz, a druga strona robi zrzut i wysyła go
jako JPEG albo samo „bez zmian”, gdy nic się nie zmieniło, więc nieruchomy
ekran kosztuje kilka bajtów. Z czasu każdego obrazu okno dobiera rozmiar,
jakość i tempo: w sieci lokalnej do dwóch obrazów na sekundę w pełnym
rozmiarze, przez wolny VPN mniejsze i nawet co pięć sekund; nigdy większe
niż okno. Przy ekranie 1920×1080 obraz ma 30–310 KB, a jego zrobienie trwa
20–70 ms. *Zapisz* zachowuje bieżący obraz; `homemesh screen laptop` zapisuje
jeden z terminala.

Wyłączony ekran (wygaszony po chwili bezczynności albo z zamkniętą klapą) nie
ma obrazu; okno mówi o tym i pokazuje go, gdy tylko ekran się włączy. *Wybudź
ekran* włącza go tak, jak poruszenie tamtą myszą: zablokowany pozostaje
zablokowany, a nieużywany znów zgaśnie jak zwykle. Przy kilku monitorach widać
te włączone.

Na oglądanym komputerze, dopóki ktoś ogląda, powiadomienie mówi, kto.
*Pozwól innym komputerom oglądać ten ekran* (w *Co widzą inne komputery*,
domyślnie włączone) wyłącza podgląd; pozostałe komputery mają wtedy szare
*Pokaż ekran…*. Zrzuty, zależnie od pulpitu:
- X11: sam HomeMesh, przez Xlib;
- kompozytory wlroots (labwc, sway, Wayfire, Hyprland, niri…): `grim`;
- KDE Plasma: `spectacle`;
- GNOME: portal ScreenCast przez PipeWire i GStreamer. GNOME nie pozwala
  innym programom robić zrzutów po cichu (jego portal Screenshot za każdym
  razem błyska ekranem i zapisuje plik), więc HomeMesh pyta raz, zaraz po
  *Włącz* albo przyciskiem *Zezwól…* w oknie: wybierz ekran, zostaw
  *Zapamiętaj*. Gdy ktoś ogląda, GNOME pokazuje też własny znak udostępniania
  ekranu.

Czego pulpitowi brakuje (`grim`, `spectacle`, wtyczki PipeWire dla
GStreamera), okno proponuje zainstalować. Komunikaty i ekran trafiają do
pulpitu także bez systemd: HomeMesh znajduje go wśród procesów twojej sesji.

## W terminalu

    homemesh                 # okno (na pulpicie)
    homemesh status          # ten komputer i grupa
    homemesh enable          # włącz udostępnianie (pyta o hasło administratora)
    homemesh disable         # wyłącz je, przywracając poprzednie ustawienia
    homemesh pair            # wybierz komputer w pobliżu i połącz kodem
    homemesh pair --wait     # czekaj, aż inny komputer się połączy
    homemesh pair NAZWA|ADRES[:PORT]
    homemesh invite          # link dla komputera gdzie indziej (przez VPN)
    homemesh invite --cancel
    homemesh join LINK       # dołącz do grupy z zaproszeniem
    homemesh remove NAZWA    # usuń komputer z grupy
    homemesh sync            # uzgodnij grupę teraz
    homemesh share           # co widzą inne komputery
    homemesh share add ~/Publiczny [--readonly]
    homemesh share remove ~/Publiczny
    homemesh share home      # z powrotem cały katalog domowy
    homemesh share terminal on|off   # czy połączone komputery mogą tu uruchamiać polecenia
    homemesh share screen on|off     # czy mogą oglądać ten ekran
    homemesh autostart on|off
    homemesh rename NAZWA    # zmień nazwę tego komputera w sieci
    homemesh away            # ustaw Tailscale do dostępu spoza domu
    homemesh away off        # wyłącz Tailscale z powrotem
    homemesh away off --uninstall    # wyloguj i usuń Tailscale
    homemesh message NAZWA TEKST [--seconds N] [--anonymous]
    homemesh screen NAZWA [-o PLIK]  # zapisz zrzut ekranu tamtego komputera
    homemesh nickname NAZWA [NOWA NAZWA|--reset]   # własna nazwa tamtego komputera
    homemesh access NAZWA [files|terminal|screen|messages on|off]   # co może tutaj
    homemesh reset           # opuść grupę i usuń ustawienia HomeMesh

## Jak to działa

**Włączenie udostępniania** uruchamia małego pomocnika z uprawnieniami roota
(`/usr/lib/homemesh/homemesh-helper`) przez polkit albo `sudo` w terminalu.
Pomocnik:
- ustawia `sshd` tak, żeby przyjmował logowanie tylko kluczem
  (`/etc/ssh/sshd_config.d/10-homemesh.conf`);
- uruchamia go przy starcie systemu, z systemd, OpenRC, runit, s6 albo dinit;
- otwiera zaporę (ufw albo firewalld) dla sieci lokalnej: 22/tcp, 41753/udp i
  41753–41762/tcp, a na interfejsach VPN SSH i 41753–41762/tcp, dla zaproszeń;
- włącza mDNS, jeśli `nazwa.local` jeszcze nie działa: w systemd-resolved
  (`/etc/systemd/resolved.conf.d/zz-homemesh-mdns.conf`; jako ostatni plik
  nadpisuje też wcześniejsze `MulticastDNS=no`), a jeśli się nie da, przez Avahi.

*Wyłącz* przywraca to, co było wcześniej. Ustawianie Tailscale idzie przez
tego samego pomocnika (patrz [Poza domem](#poza-domem)); wyłączenie
udostępniania zostawia Tailscale w spokoju.

**Znajdowanie komputerów**: gdy okno jest otwarte, HomeMesh ogłasza się w sieci
lokalnej rozgłoszeniem UDP. Działa to bez Avahi. Po zamknięciu okna
rozgłaszanie ustaje.

**Parowanie** wymienia klucze SSH przez TCP. Kod liczony jest ze wszystkiego,
co komputery wymieniły, a strona odpowiadająca najpierw zobowiązuje się do
swojej liczby losowej i ujawnia ją dopiero potem. To schemat porównania liczb
z Bluetooth: ktoś po drodze ma jedną szansę na milion, że kody wyjdą zgodne.

**Zaproszenia** zastępują osobę, która w domu potwierdziłaby kod. Link zawiera
losowy klucz 128-bitowy; powitania wskazują zaproszenie identyfikatorem
wyliczonym z klucza, a po zwykłej wymianie każda strona wysyła HMAC kluczem z
całej wymiany, najpierw komputer z zaproszeniem. Klucz nigdy więc nie podróżuje,
a dowód obowiązuje tylko dla wymienionych kluczy i tylko w tym jednym
połączeniu. Zaproszony komputer próbuje kolejno dziesięciu portów łączenia
(druga osoba na komputerze w domu ma następny). W domu zaproszenie przyjmuje
okno, dopóki jest otwarte, a `homemesh watch` nasłuchuje na porcie łączenia
tak długo, jak czeka zaproszenie, i tylko wtedy. Oba przyjmują je tylko z sieci
lokalnej albo przez VPN (adres Tailscale, który przychodzi trasą domyślną, jest
odrzucany: niektórzy dostawcy internetu też używają tego zakresu).

**Pliki**: każda strona zapisuje
- klucz drugiej w `~/.ssh/authorized_keys`, ważny tylko z adresów prywatnych i
  z adresów VPN tego komputera;
- jej klucz hosta w `~/.config/homemesh/known_hosts`, więc nigdy nie pada
  pytanie „czy ufasz temu komputerowi”;
- wpis w `~/.config/homemesh/ssh_config`, wczytywanym na początku
  `~/.ssh/config`;
- zakładki dla GTK (`~/.config/gtk-3.0/bookmarks`) i KDE
  (`~/.local/share/user-places.xbel`).

HomeMesh loguje się własnym kluczem (`~/.config/homemesh/id_ed25519`). Nie
rusza twoich kluczy ani żadnej linii, której sam nie dopisał.

**Grupa**: każdy komputer ma kartę (nazwa, użytkownik, katalog domowy, klucze,
adresy VPN). Przy każdym kontakcie (otwarte okno, logowanie, parowanie, nowy
adres VPN) członkowie wymieniają się tym, co wiedzą, przez `ssh … homemesh
sync-serve`. Wygrywa nowsza karta, a usunięcie zostawia datowany ślad, więc też
się rozchodzi. Adresy VPN zostają na karcie, gdy VPN nie działa (Tailscale łączy
się chwilę po zalogowaniu), dopóki nie milczy przez pół roku albo nie zostanie
wyłączony w HomeMesh.

**Listy polecające**: przy uzgadnianiu każdy z dwóch członków podpisuje też
kartę drugiego swoim kluczem HomeMesh (`ssh-keygen -Y sign`) i przekazuje mu
podpis. Członek, który odrzuca klucz jakiegoś komputera, bo nikt, kto mógłby mu
o nim powiedzieć, nie był włączony w tym samym czasie, dostaje od tego
komputera jego kartę z takim listem jako jeden pakiet UDP (41753/udp). Jeśli
zna członka, który podpisał, sprawdza podpis i przyjmuje kartę dokładnie tak,
jakby ten członek mu o niej powiedział. Do tego czasu okno i `homemesh status`
mówią, że członek jeszcze nie zna tego komputera, i co pomoże. Komunikat i
podgląd ekranu po odrzuconym kluczu też wysyłają listy i próbują jeszcze raz.
Członek, który zna już ten komputer, ale stracił wiersz z jego kluczem, zapisuje
go od nowa.

**Usunięte komputery**: komputer usunięty z grupy widzi tylko, że jego klucz
jest odrzucany. Dlatego gdy pyta, czy członek grupy jest włączony, dostaje od
niego odpowiedź, że został usunięty, a okno i `homemesh status` to pokazują.
Listów wtedy nie wysyła, bo nie mogą cofać usunięcia. Nic nie znika na nim samo;
usunięcie tego członka także tutaj odbiera mu dostęp i niczego nie zmienia w
reszcie grupy.

**Po zalogowaniu**: krótkie zadanie z autostartu (do wyłączenia) uzgadnia grupę
i montuje komputery oznaczone *Podłączaj po zalogowaniu*, po czym się kończy.

**Wyłączone komputery**: to samo ustawienie uruchamia `homemesh watch`, jeden
proces zajmujący około 15 MB, który kończy się razem z sesją pulpitu. Dopisuje
*(off)* przed nazwą zakładki, gdzie żaden menedżer plików go nie utnie, i
zdejmuje, gdy komputer wróci; nazwy, które sam nadałeś zakładkom, zostają.
Włączony komputer jest pytany raz na minutę jednym pakietem UDP pod jego adres
(41753/udp); nic nie jest rozgłaszane i jego `sshd` nic nie zapisuje w
dzienniku. Wyłączony jest wyszukiwany co pięć minut, ale po włączeniu widać go
od razu, bo sam pyta pozostałe. Odpowiedź dostają tylko połączone komputery i te
usunięte. Komputery z HomeMesh starszym niż 0.5 albo takie, na których nikt się
nie zalogował, są zamiast tego sprawdzane połączeniem SSH co trzy minuty. Te same
pakiety pokazują, że sieć lokalna między dwoma komputerami [się
zrywa](docs/local-network.pl.md); komputery mówią o tym sobie nawzajem.

## Bezpieczeństwo

- Przy udostępnionym całym katalogu domowym połączone komputery ufają sobie w
  pełni: prawo zapisu w katalogu domowym jest tyle samo warte co uruchamianie
  tam programów, a z włączonym terminalem (domyślnie) uruchamiają je wprost.
  Łącz tylko własne komputery albo udostępniaj wybrane foldery.
- Klucze połączonych komputerów nie przekierowują portów, agenta SSH ani X11.
- To, czego jednemu komputerowi nie wolno (*Uprawnienia…*), odrzuca ta strona,
  bramką, przez którą idzie jego klucz; to, co chowa jego okno, oszczędza
  tylko odmowy. Komputer, któremu wolno uruchamiać polecenia, może obejść
  resztę.
- Połączone komputery mogą oglądać ten ekran, chyba że to wyłączysz; dopóki
  oglądają, powiadomienie mówi, kto. Jako nadawca komunikatu pojawia się tylko
  nazwa komputera z grupy, nigdy dowolny tekst.
- Klucze działają tylko z adresów prywatnych i z adresów VPN danego komputera.
  `sshd` przestaje przyjmować hasła przez sieć.
- Parowanie i wykrywanie przyjmują tylko sieć lokalną (oraz adresy
  Tailscale/NetBird przy parowaniu po adresie z terminala i przy zaproszeniach).
- Link z zaproszeniem jest przez dobę, albo do użycia lub odwołania, tyle wart
  co klucz do Twojej grupy; działa tylko z Twojej sieci VPN albo sieci domowej.
  Otwarcie linku nigdy samo nie łączy: okno najpierw pyta, a próbowane są tylko
  adresy sieci prywatnych i VPN.
- List polecający wnosi tylko kartę, którą podpisujący widział, podpisaną w
  całości, i tylko od członka, któremu ten komputer już ufa: kto skopiuje go z
  sieci, może przekazać tę kartę i nic więcej. Listy są przyjmowane z tych
  samych adresów co parowanie, po kilka naraz.

## Stan

Wersja 0.18: młoda. Sprawdzona między komputerami z systemami opartymi na Archu,
z GNOME, KDE Plasma i LXQt. Oznaczanie wyłączonych komputerów sprawdzone z
pcmanfm-qt; obsługa Dolphina, instalowanie pakietów poza Archem i systemy bez
systemd (OpenRC, runit, s6, dinit) są napisane, ale jeszcze nie sprawdzone na
żywo. Komunikaty i ekran sprawdzone na labwc i przez portal ScreenCast z
xdg-desktop-portal-wlr; portal GNOME, spectacle w KDE i X11 oraz
wybudzanie ekranu w KDE i GNOME są napisane, ale jeszcze nie sprawdzone na
tych pulpitach. Zaproszenia są sprawdzone na
prywatnych instancjach sshd i w oknie, jeszcze nie między dwoma prawdziwymi
komputerami w różnych miejscach; tak samo własne nazwy i uprawnienia dla
każdego komputera osobno. Pytania przy usuwaniu pakietu sprawdzone z pacmanem
w piaskownicy, jeszcze nie w graficznym menedżerze pakietów. Kolor i tytuł
zdalnego terminala sprawdzone w Alacritty, foot, kitty, Konsole, QTerminal,
LXTerminal i xterm, jeszcze nie w Konsoli GNOME ani w Ptyxis. Zgłoszenia mile
widziane.

## Odinstalowanie

    sudo pacman -R homemesh      # albo homemesh-git

Pakiet pyta, czy cofnąć też ustawienia HomeMesh:
- **Ustawienia** (Enter: tak): każdy użytkownik tego komputera opuszcza swoją
  grupę, znikają klucze połączonych komputerów, zakładki i autostart, a `sshd`,
  zapora i mDNS wracają do stanu sprzed HomeMesh. To samo robią `homemesh reset`
  i `homemesh disable`. Jeśli odpowiesz „nie”, połączone komputery nadal mogą
  się logować przez SSH.
- **Tailscale** (Enter: nie): wylogowuje ten komputer, wyłącza usługę i usuwa
  jej ustawienia. Sam pakiet `tailscale` zostaje, bo pacman jest w tej chwili
  zajęty: `sudo pacman -R tailscale`.

Z `--noconfirm`, w graficznym menedżerze pakietów albo po minucie bez odpowiedzi
ustawienia znikają, a Tailscale zostaje. Zamiana `homemesh` na `homemesh-git`
(lub odwrotnie) niczego nie rusza.

## Dla programistów

    make test                            # 338 testów, przed wydaniem; integracyjne uruchamiają prywatne instancje sshd
    packaging/arch/build-local.sh        # pakiet z drzewa roboczego
    homemesh --demo --screenshot x.png   # okno z wymyślonymi komputerami

Instalacja z AUR sprawdza tylko, czy moduły ładują się w twoim Pythonie, co
trwa ułamek sekundy; testy przechodzą tutaj przed każdym wydaniem.
`build-local.sh` uruchamia szybkie testy (`HOMEMESH_QUICK_TESTS=1`, kilka
sekund): bez instancji sshd, bez prawdziwego parowania, nic w sieci.

## Tłumaczenia

Interfejs mówi po angielsku i po polsku. Teksty w kodzie są angielskie, a
tłumaczenia idą przez gettext; polskie są w `po/pl.po`. Nowy język: `make pot`,
skopiuj `po/homemesh.pot` do `po/<język>.po`, przetłumacz (pola `{…}` zostają),
potem `make mo` i `LANGUAGE=<język> bin/homemesh`. `make test` sprawdza, czy
każdy tekst ma tłumaczenie z tymi samymi polami.

## Jeśli piszesz o HomeMesh

Gotowe opisy po angielsku i po polsku, od jednej linijki do pełnej listy
funkcji, są w [docs/descriptions.md](docs/descriptions.md); zrzuty ekranu w
[docs/screenshots](docs/screenshots).

## Licencja

MIT
