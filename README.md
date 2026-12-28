# HomeMesh

**English** · [Polski](README.pl.md)

The home folders of all your computers, right in your file manager. Pair two
computers once with a six-digit code, like Bluetooth devices, and each one
shows up in the sidebar of Nautilus, Dolphin, Thunar, Nemo or Caja: click it
and you are browsing, copying and editing files on the other computer. At
home over the local network; away from home through a VPN, if you have one.

No Samba, no NFS, no server to run: underneath is plain SSH/SFTP, which every
Linux computer already has.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/en/overview-dark.png">
  <img alt="The HomeMesh window: this computer with its sharing switch, what other computers see, with a red warning that paired computers can run commands here and a Turn off button, access from away and login tasks; paired computers with their status, a Connect at login checkbox, terminal and Open buttons and a menu with Send a message and Show the screen; a computer nearby ready to pair; under Elsewhere, buttons to use an invitation and to invite a computer" src="docs/screenshots/en/overview-light.png" width="544">
</picture>

## At a glance

| | |
|---|---|
| **Three clicks** | *Turn on* sharing, open HomeMesh on the other computer, click *Connect* and check that both screens show the same code. A bar at the top of the window always says what to do next and offers a fix when something is wrong. |
| **Paired like Bluetooth** | Computers swap SSH keys and compare a six-digit code. If the codes match, nobody on the network tampered with the exchange. No passwords, no typing addresses. A computer elsewhere joins with an invitation link instead. |
| **Introductions** | Pair a new computer with any member of the group and it gets to know all of them; members it never met learn about it the next time they talk. Members that are never on together with the one that paired it, such as two systems that take turns on one laptop, take its signed letter of introduction instead. Removing a computer spreads the same way. |
| **Your file manager** | Paired computers appear as bookmarks in GTK file managers (GVfs) and in Dolphin (KIO). A click mounts; optionally they mount at login. A computer that is off is marked: *(off) laptop*. |
| **Choose what to share** | The whole home folder, or only chosen folders, each read-write or read-only. Chosen folders are served from a sandbox: the rest of your home, your keys and the system are simply not there. |
| **A terminal on the other computer** | The terminal button next to *Open* logs in to that computer in your own terminal program, at home or through the VPN, in a window tinted with that computer's own color and titled *[Remote: name]*. On by default with the whole home folder, under a red warning with *Turn off* right in the window. |
| **A message across the screen** | *Send a message…* in a computer's ⋮ menu shows your text in large letters across its whole screen, dark and plain, for as long as you choose or until someone clicks. *From laptop* underneath if you like. |
| **Names of your own** | *Rename…* in a computer's ⋮ menu gives it any name, such as *Anna's laptop*: in the window and in the file manager's sidebar, on this computer only. |
| **Each computer its own rights** | *Permissions…* in the same menu lets one computer do less than the others: no files, no terminal, not this screen, no messages from it, each on or off by itself. That computer hides what it may not do. |
| **A look at the screen** | *Show the screen…* opens a live view of the other computer's screen: a picture a second or so, only when something changed, smaller and rarer on a slow network. A notification on that screen says who is looking, and each computer can turn it off. |
| **Away from home** | One click sets up Tailscale: HomeMesh installs it, starts it and opens the login page; no commands. Already have NetBird, ZeroTier, Yggdrasil, Nebula or WireGuard? It finds them by itself. Each connection goes over the local network when possible and through the VPN otherwise, with the same bookmarks. |
| **Copes with a shaky network** | Where the local network keeps losing the way between two computers (a Wi-Fi mesh that is slow to notice that a laptop moved, for example), connections go through the VPN first until it has been quiet for three days: about as fast at home, and open folders stay open. The window says so and [what helps](docs/local-network.md). |
| **Light** | GTK 4 without libadwaita, so it fits any desktop. No system daemon: sharing is the system's `sshd`; the window is needed only to find and pair computers, and one small process in your session marks the ones that are off. Works with or without systemd. |
| **Terminal too** | Everything the window does, `homemesh` does in a terminal, so headless machines can join. |

## Screenshots

<table>
<tr>
<td width="50%" valign="top">

**Pairing**: both computers show the same code.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/en/pair-dark.png">
  <img alt="Pairing window with the code 482 913 and buttons Does not match and Matches" src="docs/screenshots/en/pair-light.png">
</picture>

**What other computers see**: everything, or chosen folders.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/en/share-dark.png">
  <img alt="Sharing window: whole home folder (with the terminal option) or only chosen folders, with Public read-write and Music read-only" src="docs/screenshots/en/share-light.png">
</picture>

</td>
<td width="50%" valign="top">

**Away from home**: Tailscale set up with one click.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/en/away-dark.png">
  <img alt="Access from away window offering to set up Tailscale" src="docs/screenshots/en/away-light.png">
</picture>

**A computer elsewhere**: an invitation link.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/en/invite-dark.png">
  <img alt="Invitation window with a homemesh:invite link, a Copy button, how long it works, and buttons Cancel the invitation and Close" src="docs/screenshots/en/invite-light.png">
</picture>

</td>
</tr>
</table>

The interface speaks English and Polish; [translations](#translations) are welcome.

## Install

From the AUR, the latest release or the development version:

    paru -S homemesh          # or: yay -S homemesh
    paru -S homemesh-git

From a checkout:

    packaging/arch/build-local.sh
    sudo pacman -U build/arch/homemesh-*.pkg.tar.zst

Needs `openssh`, `python-gobject`, `gtk4` and `polkit`. Optional: `gvfs` for
GTK file managers, `kio-extras` for Dolphin, `bubblewrap` for sharing only
chosen folders, `avahi` and `nss-mdns` for `name.local` addresses on systems
without systemd-resolved. When something is missing, HomeMesh shows *Install
missing packages* and installs it with your distribution's package manager
(pacman, apt, dnf, zypper, xbps or apk); in a terminal it asks first, or
`homemesh enable --install`.

## Quick start

1. Open **HomeMesh** and click **Turn on**. The computer asks for the
   administrator password once.
2. Do the same on another computer on the same network. It appears under
   *Nearby*. The window looks for other computers for five minutes after it
   opens; **Search** starts that again, on either of the two.
3. Click **Connect** and check that both screens show the same code; confirm
   on both.

The other computer is now in your file manager's sidebar. To add a third
computer, pair it with either of the two. A computer that is somewhere else
joins with an [invitation](#a-computer-elsewhere-invitations).

## Away from home

At home computers talk over the local network. Away from home they need a VPN
to find each other over the internet: two computers behind home routers
cannot connect without a helper with a public address, and the existing VPNs
do that job well. HomeMesh does not ship its own; it detects Tailscale,
NetBird, ZeroTier, Yggdrasil, Nebula and WireGuard on its own.

The simplest is Tailscale (free for personal use), and HomeMesh sets it up
for you: turn on the switch in *Away from home*, then click **Set up
Tailscale**.
After the administrator password it:
- installs Tailscale with the system's package manager (pacman, apt, dnf,
  zypper, xbps or apk). On Debian, Ubuntu and their offspring, Fedora and
  RHEL it first adds Tailscale's own signed package source, as Tailscale's
  installer does: their archives have no Tailscale or an old one, and this
  way Tailscale comes with the system's updates. Where there is no package
  at all, it takes Tailscale's static build from pkgs.tailscale.com, checked
  against its sha256, and turns on Tailscale's own updates (`tailscale set
  --auto-update`: signed releases), since nothing else would update it;
- starts `tailscaled` at boot with systemd, OpenRC, runit, s6 or dinit,
  writing the service definition itself when the package has none for that
  init system (Artix, for example);
- makes you Tailscale's operator, so the login and later changes need no
  password;
- opens the login page in your browser and carries on once you have logged in.

Do the same on every computer, with the same account (`homemesh away` does it
in a terminal). While the computers are at home they exchange their VPN
addresses; one whose VPN is off for the moment keeps its address, and another
address reaches the others by itself. From then on every connection first checks
the local network (about 40 ms at home; away from home the check gives up
after about a second) and uses the VPN only when the other computer is not
there. A computer that is not in that VPN itself (no Tailscale on it, or
Tailscale turned off) skips the VPN and the check altogether. Away from home,
files travel over your home's internet uplink, so large files are slower than
at home.

The same switch turns Tailscale off on this computer, and asks how:
- **Turn off** (`homemesh away off`): paired computers then reach it only on
  the local network, and its VPN address leaves its card at once instead of
  being kept for a VPN that is off for the moment. Tailscale stays installed
  and logged in, so turning it back on takes a second and no login.
- **Uninstall…** (`homemesh away off --uninstall`): after the administrator
  password HomeMesh logs the computer out of Tailscale, stops its service and
  removes the package (or the static build), the package source and the
  service definition it added, and Tailscale's state in `/var/lib/tailscale`.
  The window lists what goes before it goes. When the package manager would
  refuse (another package needs Tailscale), nothing is stopped or logged out.

A VPN you run by hand stays on: turn it off where you set it up.

The VPN also helps at home where the [local network keeps
breaking](docs/local-network.md): after the second break in three days SSH
tries the VPN first.

## A computer elsewhere: invitations

Pairing with a code needs someone at both computers. For a computer that is
somewhere else, say at work or with your parents, make an invitation at home:
*Elsewhere* → **Invite…** (`homemesh invite`). It is a link:

    homemesh:invite?from=desk&at=100.101.102.103&key=…

Send it to yourself, by e-mail or a messenger, say. On the other computer,
open the link (HomeMesh handles `homemesh:` links) or paste it under **Use an
invitation…** (`homemesh join LINK`), and click **Join**. Nobody has to confirm
anything at home: the key in the link does. The new computer is then paired
with the one that invited it, and the rest of the group learns about it as
usual. A notification at home says that it joined.

What it takes:
- **The same VPN on both**, such as Tailscale with the same account
  (*Away from home*): the invitation names this computer's VPN addresses, and
  that is the only way the two reach each other, during pairing and afterwards.
  Without a VPN, the window offers to set up Tailscale first.
- **The computer at home on, with you logged in**, until the other one has
  joined. The window may be closed: the watcher in your session waits for the
  invited computer. Without a desktop session, `homemesh invite` waits itself.
- **HomeMesh 0.11 or later on both.**

An invitation works once and for a day; there is one at a time, and **Cancel
the invitation** (`homemesh invite --cancel`) ends it early. Whoever has the
link and is in the same VPN or on your home network can join your group, so
treat the link like a key. Sharing set up by an older HomeMesh with ufw or
firewalld opened only SSH to VPNs; the first invitation opens the pairing ports
to them as well, after the administrator password.

## What other computers see

- **The whole home folder** (default): the same access as your own account,
  settings and keys included. Pair only your own computers.
  - **Also running commands (terminal)**, on by default: paired computers can
    open a terminal here (the *Terminal* button on their side) and run any
    program, as you. The main window says so in red, with *Turn off* next to
    it. Off, they get files only: SFTP and group syncing go through
    `homemesh gate`, everything else is refused. That stops casual use, not a
    determined one, as write access to `~/.bashrc` or autostart is enough to
    plant a command; for a real limit, share chosen folders.
- **Only chosen folders**, each read-write or read-only. Paired computers then
  get SFTP only, served by `sftp-server` inside a [bubblewrap](https://github.com/containers/bubblewrap)
  sandbox that holds an otherwise empty home folder with just those folders.
  There is no shell, no port forwarding, no `~/.ssh`, no `/etc` beyond a
  one-line `passwd`. A change ends running sessions, so it applies at once.

Port, agent and X11 forwarding are off for paired keys in every mode
(`restrict` in `authorized_keys`).

The *Terminal* button runs `ssh` with HomeMesh's own configuration in
`xdg-terminal-exec` when it is installed, otherwise in the terminal set in
Plasma, `$TERMINAL`, the desktop's own terminal or a common one (Ptyxis, GNOME
Console, Konsole, xfce4-terminal, kitty, foot, Alacritty, xterm…). It hides
for computers where the terminal is turned off; HomeMesh before 0.8 has no
such setting and allows commands with the whole home folder shared.

So that it is not taken for a window on this computer, the terminal takes
the other computer's color: the background is tinted with that computer's
own hue (one of twelve, from its id), light in a light terminal and dark in
a dark one. When the terminal's background already has a hue of its own
close to that one, the hue across the color wheel is used instead. The
window's title starts with *[Remote: name]*, also when the shell over there
sets titles of its own, so the title bar and the task bar say it too: ssh
runs in a pseudo-terminal of HomeMesh's, which puts that in front of every
title on its way to the window and brings the colors back after `reset`.
The colors come back when the connection ends. It works through escape
sequences from xterm (OSC 11 for the background, OSC 0 and 2 for the
title), so on any desktop, X11 or Wayland, without terminal profiles;
tested with Alacritty, foot, kitty, Konsole, QTerminal, LXTerminal and
xterm, and the terminals built on VTE (GNOME Console, Ptyxis,
xfce4-terminal…) read them as LXTerminal does.

## One computer at a time

**Rename…** in the ⋮ menu of a paired computer gives it a name of your own,
any text up to 60 characters, such as *Anna's laptop – kitchen*. It shows in
the window, in `homemesh status` and on the bookmark in the file manager's
sidebar (GTK and Dolphin), on this computer only: the computer keeps its own
name on the network, and its address (`sftp://laptop.local/…`) stays the
same. A bookmark you renamed in the file manager keeps your name until the
next rename here. An empty name brings back the computer's own.

**Permissions…** lets one computer do less than *What other computers see*
allows them all:
- **Browse and change files**: off, it gets no SFTP at all;
- **Run commands (terminal)**: goes with files, as whoever runs commands
  reaches every file anyway;
- **Look at this screen**;
- **Show messages on this screen**: off, its messages are turned away.

The key of a computer allowed less goes through `homemesh gate ID` in
`authorized_keys`, so the gate knows whose request it is and answers each by
itself; commands, where still allowed, run in your login shell as without it.
Taking files or commands away ends the folders that computer has open, so it
applies now (computers without limits may have to open theirs again too: their
sessions cannot be told apart). The window lists the limits under *What other
computers see*. With commands
allowed, a computer can get round the other limits (it runs programs as
you), so for it they are a matter of manners, not a wall.

The two computers tell each other what they allow whenever they sync, so the
other one hides *Open*, the terminal, *Show the screen…* or *Send a
message…*, and drops the bookmark while it gets no files. That needs HomeMesh
0.13 on both; an older one sees the refusal instead.

## Messages and the screen

Both are in the ⋮ menu of a paired computer, next to *Remove from the group…*,
and both work only when that computer is reachable and has HomeMesh 0.9 or
later.

**Send a message…** shows your text across the whole screen of the other
computer, in white on dark, on every monitor: for 5, 10, 15, 30 or 45
seconds, a minute, five minutes, a time of your own up to an hour (*Custom…*,
in seconds or minutes), or until someone clicks or presses Esc. Nothing else
there draws the eye: only the seconds left, small and dim in the bottom left
corner, and a small *Esc* in the bottom right. *Show who sends it* adds *from
laptop* underneath. When that screen is locked, the window says so here and
the countdown there waits for the screen to be unlocked. In a terminal:
`homemesh message laptop "Dinner is ready" --seconds 30`.

**Show the screen…** opens a window with the other computer's screen. It is
pictures, not video: the window asks for one picture at a time, and the
other side takes a screenshot and sends it as JPEG, or only "the same" when
nothing changed, so a still screen costs a few bytes. From how long each
picture takes, the window chooses size, quality and pace: on the local
network up to two pictures a second at full size, through a slow VPN
smaller and down to one every five seconds; never larger than the window.
On a 1920×1080 screen a picture is 30–310 KB and takes 20–70 ms to make.
*Save* keeps the current picture; `homemesh screen laptop` saves one from a
terminal.

A screen that is off (blanked after a while, or a closed lid) has no picture;
the window says so and shows it as soon as it turns on. *Wake the screen* turns
it on, like a nudge of the mouse there: a locked screen stays locked, and left
alone the screen goes off again as usual. With several monitors you see the
ones that are on.

On the watched computer, while someone looks, a notification says who.
*Let other computers see this screen* (in *What other computers see*, on by
default) turns it off; the others then grey out *Show the screen…*.
Screenshots come, by desktop:
- X11: from HomeMesh itself, through Xlib;
- wlroots compositors (labwc, sway, Wayfire, Hyprland, niri…): `grim`;
- KDE Plasma: `spectacle`;
- GNOME: the ScreenCast portal through PipeWire and GStreamer. GNOME lets
  no other program take screenshots quietly (its Screenshot portal flashes
  the screen and saves a file each time), so HomeMesh asks once, right after
  *Turn on* or with *Allow…* in the window: pick the screen, keep *Remember*.
  GNOME then shows its own screen-sharing sign while someone looks.

What a desktop lacks (`grim`, `spectacle`, GStreamer's PipeWire plugin), the
window offers to install. Messages and the screen reach the desktop without
systemd: HomeMesh finds it among the processes of your session.

## Command line

    homemesh                 # the window (on a desktop)
    homemesh status          # this computer and the group
    homemesh enable          # turn sharing on (asks for the admin password)
    homemesh disable         # turn it off, restoring the previous settings
    homemesh pair            # pick a computer nearby and pair with a code
    homemesh pair --wait     # wait for another computer to pair with this one
    homemesh pair NAME|ADDRESS[:PORT]
    homemesh invite          # a link for a computer elsewhere (through a VPN)
    homemesh invite --cancel
    homemesh join LINK       # join a group with an invitation
    homemesh remove NAME     # remove a computer from the group
    homemesh sync            # catch up with the group now
    homemesh share           # what other computers see
    homemesh share add ~/Public [--readonly]
    homemesh share remove ~/Public
    homemesh share home      # back to the whole home folder
    homemesh share terminal on|off   # may paired computers run commands here
    homemesh share screen on|off     # may they look at this screen
    homemesh autostart on|off
    homemesh rename NAME     # rename this computer on the network
    homemesh away            # set up Tailscale for access from away
    homemesh away off        # turn Tailscale off again
    homemesh away off --uninstall    # log out and remove Tailscale
    homemesh message NAME TEXT [--seconds N] [--anonymous]
    homemesh screen NAME [-o FILE]   # save a screenshot of that computer
    homemesh nickname NAME [NEW NAME|--reset]   # a name of your own for that computer
    homemesh access NAME [files|terminal|screen|messages on|off]   # what it may do here
    homemesh reset           # leave the group and remove HomeMesh's settings

## How it works

**Turning sharing on** runs a small root helper (`/usr/lib/homemesh/homemesh-helper`)
through polkit, or `sudo` in a terminal. It:
- makes `sshd` accept key logins only (`/etc/ssh/sshd_config.d/10-homemesh.conf`);
- starts it at boot, with systemd, OpenRC, runit, s6 or dinit;
- opens the firewall (ufw or firewalld) for the local network: 22/tcp,
  41753/udp and 41753–41762/tcp; and on the VPN interfaces SSH and
  41753–41762/tcp, for invitations;
- turns on mDNS if `name.local` does not work yet, in systemd-resolved
  (`/etc/systemd/resolved.conf.d/zz-homemesh-mdns.conf`; being last, it also
  overrides a `MulticastDNS=no` set there before) or else with Avahi.

*Turn off* puts back what was there before. Setting up Tailscale goes through
the same helper (see [Away from home](#away-from-home)); turning sharing off
leaves Tailscale alone.

**Finding computers**: while the window is open, HomeMesh announces itself on
the local network over UDP broadcast. This works without Avahi. Broadcasting
stops once the window is closed.

**Pairing** swaps SSH keys over TCP. The code is computed from everything
swapped, and the answering side first commits to its random number and reveals
it only afterwards. This is the numeric comparison scheme of Bluetooth: someone
in the middle has one chance in a million of producing matching codes.

**Invitations** stand in for the person who would confirm the code at home.
The link holds a random 128-bit key; the hellos name the invitation by an id
derived from it, and after the usual exchange each side sends an HMAC with the
key over everything swapped, the computer with the invitation first. So the
key never travels, and a proof holds only for the keys that were swapped, on
that one connection. The invited computer tries the ten pairing ports in turn
(a second person on the computer at home has the next one). At home the
window takes the invitation while it is open, and `homemesh watch` listens on a
pairing port as long as an invitation waits, and only then. Both take it only
from the local network or through a VPN (a Tailscale address that comes over
the default route is refused: some internet providers use that range too).

**Files**: each side writes
- the other's key into `~/.ssh/authorized_keys`, valid only from private
  addresses and from that computer's own VPN addresses;
- its host key into `~/.config/homemesh/known_hosts`, so there is never an
  "are you sure you trust this host" question;
- an entry into `~/.config/homemesh/ssh_config`, included at the top of
  `~/.ssh/config`;
- bookmarks for GTK (`~/.config/gtk-3.0/bookmarks`) and KDE
  (`~/.local/share/user-places.xbel`).

HomeMesh logs in with a key of its own (`~/.config/homemesh/id_ed25519`). It
never touches your keys or any line it did not write.

**The group**: every computer has a card (name, user, home folder, keys, VPN
addresses). Whenever members talk (window open, login, pairing, another VPN
address), they swap what they know through `ssh … homemesh sync-serve`. The
newer card wins, and removals leave a dated tombstone so they spread too. VPN
addresses stay on the card while the VPN is down (Tailscale connects a moment
after login), until it has been down for half a year or is turned off in
HomeMesh.

**Letters of introduction**: when two members sync, each also signs the
other's card with its HomeMesh key (`ssh-keygen -Y sign`) and hands the
signature over. A member that refuses a computer's key, because nobody who
could tell it about that computer has been on at the same time, gets the
computer's card with such a letter as one UDP packet (41753/udp) from the
computer itself. If it knows the member that signed, it checks the signature
and takes the card in, exactly as if that member had told it. Until then the
window and `homemesh status` say that the member does not know this computer
yet, and what helps. A message or a look at the screen that meets a refused key
sends the letters, too, and tries once more. A member that knows the computer
already, but has lost the line with its key, writes it again.

**Removed computers**: a computer that was removed from the group sees only
that its key is refused. So when it asks whether a member is on, that member
answers that it was removed, and the window and `homemesh status` say so. Its
letters are not sent then: they must not undo a removal. Nothing is deleted on
it by itself; removing the member there, too, ends that member's access and
changes nothing for the rest of the group.

**At login**: a short task (XDG autostart, can be turned off) catches up with
the group and mounts the computers marked *Connect at login*, then exits.

**Computers that are off**: the same setting starts `homemesh watch`, one
process of about 15 MB that ends with the desktop session. It puts *(off)* in
front of a bookmark's name, where no file manager cuts it off, and takes it
away again; names you gave the bookmarks stay. A computer that is on is asked
once a minute with a single UDP packet to its own address (41753/udp); nothing
is broadcast, and nothing is logged by its `sshd`. One that is off is looked up
every five minutes, but is noticed at once when it starts, because it asks the
others. Only paired computers get answers, and removed ones. Computers with HomeMesh older than
0.5, or with nobody logged in, are checked with an SSH connection every three
minutes instead. The same packets show when the local network between two
computers [keeps breaking](docs/local-network.md); the two tell each other.

## Security

- With the whole home folder shared, paired computers trust each other
  completely: write access to a home folder is as good as running programs
  there, and with the terminal on (the default) they run them directly.
  Pair only your own computers, or share chosen folders.
- No forwarding of ports, the SSH agent or X11 for paired keys.
- What one computer may not do (*Permissions…*) is refused on this side, by
  the gate its key goes through; what it hides on its side only spares you
  the refusal. A computer that may run commands can get round the rest.
- Paired computers may look at this screen unless you turn that off; while
  they do, a notification here says who. Messages show the name of a
  computer of the group only, never just any text as the sender.
- Keys work only from private addresses and from the peer's own VPN addresses.
  `sshd` stops accepting passwords over the network.
- Pairing and discovery only accept the local network (and Tailscale/NetBird
  addresses for pairing by address from a terminal and for invitations).
- An invitation link is as good as a key to your group for a day, or until it
  is used or cancelled; it works only from your VPN or home network. Opening a
  link never pairs by itself: the window asks first, and only addresses of
  private networks and VPNs are tried.
- A letter of introduction brings in only the card its signer saw, signed
  whole, and only from a member this computer already trusts: whoever copies
  one off the network can pass on that card and nothing else. Letters are
  taken from the same addresses as pairing, a few at a time.

## Status

Version 0.17: young. It has been tried between Arch-based computers with GNOME,
KDE Plasma and LXQt. Marking the computers that are off has been tried with
pcmanfm-qt; Dolphin's side, installing packages outside Arch and the systems
without systemd (OpenRC, runit, s6, dinit) are written but not yet tested for
real. Messages and the screen have been tried on labwc and through the
ScreenCast portal of xdg-desktop-portal-wlr; GNOME's portal, KDE's spectacle
and X11, and waking the screen on KDE and GNOME, are written but not yet
tested on those desktops. Invitations are
tested with private sshd instances and in the window, not yet between two
real computers in different places; so are names of your own and permissions
for one computer at a time. The questions at removal have been tried with
pacman in a sandbox, not yet in a graphical package manager. The remote
terminal's color and title have been tried with Alacritty, foot, kitty,
Konsole, QTerminal, LXTerminal and xterm, not yet with GNOME Console or
Ptyxis. Reports are welcome.

## Uninstall

    sudo pacman -R homemesh      # or homemesh-git

The package asks whether to undo HomeMesh's settings as well:
- **The settings** (Enter: yes): every user of this computer leaves their
  group, the paired computers' keys, bookmarks and autostart go, and `sshd`,
  the firewall and mDNS return to how they were before HomeMesh. That is
  `homemesh reset` and `homemesh disable`. If you say no, the paired computers
  can still log in over SSH.
- **Tailscale** (Enter: no): logs this computer out, turns the service off and
  deletes its settings. The `tailscale` package itself stays, as pacman is busy
  at that moment: `sudo pacman -R tailscale`.

With `--noconfirm`, in a graphical package manager, or after a minute without
an answer, the settings go and Tailscale stays. Replacing `homemesh` with
`homemesh-git`, or the other way round, keeps everything.

## Development

    make test                            # 334 tests, before a release; the integration tests run private sshd instances
    packaging/arch/build-local.sh        # package the working tree
    homemesh --demo --screenshot x.png   # render the window with made-up computers

Installing from the AUR only checks that the modules load on your Python, in
a fraction of a second; the tests run here before every release.
`build-local.sh` runs the quick tests (`HOMEMESH_QUICK_TESTS=1`, a few
seconds): no sshd instances, no real pairing, nothing on the network.

## Translations

Messages are in English in the code and translated with gettext; Polish is
in `po/pl.po`. To add a language: `make pot`, copy `po/homemesh.pot` to
`po/<language>.po`, translate it (keep the `{fields}`), then `make mo` and
run with `LANGUAGE=<language> bin/homemesh`. `make test` checks that every
message is translated and keeps its fields.

## Writing about HomeMesh

Ready-made descriptions in English and Polish, from one line to a full
feature list, are in [docs/descriptions.md](docs/descriptions.md); screenshots are in
[docs/screenshots](docs/screenshots).

## License

MIT
