# logite

A small, open source replacement for Logi Options+ on Windows. No account, no cloud: it talks
to the mouse and the keyboard directly over Bluetooth, using HID++ 2.0.

![The logite window](docs/app.png)

> **Tested only with a Logitech MX Master 3S and an MX Keys, over Bluetooth, on Windows 11.**
> Nothing else has been tried on real hardware. See [Other devices](#other-devices).

The interface is in Brazilian Portuguese for now.

## What it does

- **Buttons and keys.** Change the five buttons and the thumb wheel of the MX Master 3S and the 17
  special keys of the MX Keys: ready-made actions, your own shortcut, or a program to open.
- **Ring.** A radial menu under the cursor, with eight options and six styles.
- **Gestures.** Hold the thumb button and move: four directions.
- **Per-app profiles.** Different buttons while a chosen program is in front.
- **Switch computers.** Send the mouse and the keyboard together to another paired computer, from
  the window, the ring, any button, or `Ctrl+Alt+1/2/3`.
- **Switch at the screen border.** Reach a side, a corner or a semicircle on the border to change
  computers. It works with several monitors and ignores the borders between them. Off by default.
- **Notice.** When the devices leave, a small card shows where they went. Choose its place, how long it
  stays and whether it makes a sound, or turn it off. Another one, also shown in the window, warns when
  a device is connected to Windows but stopped answering.
- **Settings of the device.** Pointer speed, wheel force and direction, F1 to F12, key light, battery.

| Ring editor | Switching at the border |
|---|---|
| ![Ring editor](docs/ring.png) | ![Border switching](docs/border.png) |

## Install

**With the installer:** download `logite-…-setup.exe` from
[Releases](https://github.com/Pedroophss/logite/releases) and run it. It needs neither Python nor
administrator rights. The installer is not signed, so Windows SmartScreen may warn about an unknown
publisher: **More info**, then **Run anyway**.

**From source**, with Python 3.9 or newer:

```powershell
git clone https://github.com/Pedroophss/logite
cd logite
python -m pip install -r requirements.txt
pythonw logite.py
```

- **Close Logi Options+ first.** Both programs want the same buttons, so logite waits until it is
  closed. The window has a button for that.
- Closing the window leaves logite running in the tray. Right-click the tray icon to pause it, quit,
  or make it start with Windows (**Abrir com o Windows**).
- Your settings stay in `%APPDATA%\logite` when installed, or in `settings.json` next to the code when
  run from source. Uninstalling keeps them.

## Good to know

- **Coming back.** Once the devices are on the other computer, logite can only bring them back if it
  runs there too. Otherwise use the Easy-Switch buttons on the devices.
- **A sleeping target.** logite cannot tell whether the other computer is on. If it is off, the
  devices wait there until you press Easy-Switch.
- **Undoing.** Taking over a button lasts only while the device is on. Quitting logite, or turning the
  device off and on, brings the original behaviour back. Pointer speed and similar settings stay.

## Other devices

| Device | What to expect |
|---|---|
| MX Master 3S, MX Keys (Bluetooth) | Tested |
| Other Logitech devices with Easy-Switch | Found automatically; battery and switching computers should work. **Untested** |
| Buttons of any other model | Not supported yet: each model needs its list of controls in `devices.py` |
| Bolt or Unifying receiver, cable | Detection is written, but only checked with a simulated device. The two models above cannot have their buttons changed this way yet |
| macOS, Linux | Not supported. On Linux, try [Solaar](https://github.com/pwr-Solaar/Solaar) |

If you try another device, please open an issue with its model, how it connects and what happened.

## Code

| File | Role |
|---|---|
| `logite.py` | Entry point, settings, what every press means |
| `devices.py` | HID++ 2.0: discovery, buttons, settings, switching computers |
| `bluetooth.py` | Whether Windows has a device connected |
| `actions.py` | What a button can do |
| `ring.py`, `styles.py` | The radial menu and its six styles |
| `edges.py` | Switching at the screen border |
| `notice.py` | The card that shows where the devices went |
| `hooks.py`, `window.py`, `autostart.py` | Input hooks, window frame, starting with Windows |
| `ui/` | The page shown in the window |
| `installer/`, `paths.py` | Installer recipes, and where files live once installed |
| `assets/` | Sources of the drawings and the logo |

The checks use simulated devices, cursor and monitors, so they never touch your mouse:

```powershell
python tests/check_app.py core .
python tests/check_app.py ui . tests/out
```

The second one briefly opens a window.

### Building the installer

With PyInstaller (`pip install pyinstaller`) and [Inno Setup 6](https://jrsoftware.org/isinfo.php):

```powershell
python -m PyInstaller installer/logite.spec --noconfirm
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer\logite.iss
```

The result is `dist\logite-<version>-setup.exe`. The version comes from the `VERSION` file.
`installer/make_art.py` redraws the wizard's pictures, and compiling with `/DPreview` gives a small
setup without the program, to check its looks.

## License and trademarks

[MIT](LICENSE). logite is an independent project, not affiliated with, endorsed by or supported by
Logitech. Logitech, Logi, MX Master, MX Keys, Options+ and Easy-Switch are trademarks of their owner
and are used here only to say what the program works with.

Thanks to the Solaar project, whose public work documents much of what is known about HID++.
