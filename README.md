# webcamtuner

A native Qt 6 control panel for Linux webcams. Change the physical camera's V4L2 settings while a browser or meeting app uses its stream. The camera and driver determine which changes are available during capture.

![Demo mode on X11 with a synthetic test pattern](screenshots/webcamtuner-lens-demo.png)

Camera lens vector icon by DinosoftLabs. [Flaticon](https://www.flaticon.com/free-icon/camera-lens_3515521)

## Install on Pop!_OS or Ubuntu

Extract the source archive, open a terminal in the extracted webcamtuner directory and run the following as your regular user.

```bash
./install.sh
webcamtuner
```

If the archive extractor dropped executable permissions, run `bash install.sh`. The installer targets distributions with Python 3.10 or later. It uses the system Python, creates a private virtual environment and adds a menu launcher and a command in `~/.local/bin`. It uses sudo only to install missing distribution packages. Initial installation needs access to apt and PyPI. The app runs offline.

- Open **webcamtuner** from the application menu or run `~/.local/bin/webcamtuner` if the short command isn't on your PATH yet.
- For a smaller installation without OpenCV, use `./install.sh --no-preview` on a fresh install. Rerun the normal installer to add preview.
- Run `webcamtuner --demo` to try two simulated cameras and a moving color test pattern. Demo profiles and preferences are isolated. The test pattern exercises capture and display, and does not simulate image processing.
- Run `webcamtuner --minimized` to start minimized or `webcamtuner --version` to check the installed version.
- To update, rerun the installer from a newer release. Close the app before running `./uninstall.sh`. Uninstall removes the private environment, launcher, autostart entry, icon and command. It keeps profiles, preferences and logs.

## Use with Chrome, Firefox, OmeTV, Meet, Zoom or Discord

1. Select the same physical camera in both applications. For a Logitech C270, choose the C270 entry by name. Device numbers can change after reconnection.
2. Keep **Preview** off and start video in the other app. Choose **Controls only** to hide the preview panel.
3. Move brightness or saturation while watching the browser's own video preview. Dragging sends coalesced updates every 75 ms and releasing sends the last value. You can also type a number and press Enter. The small tick marks the device default.
4. Switch off automatic white balance to edit temperature. Choose a manual-compatible exposure mode to edit exposure time. The available modes and limits come from the driver. Expand **Advanced settings** for other supported controls.
5. Choose **Save profile** and enter a name. Select it from the profile list to apply it later. Closing webcamtuner leaves the hardware settings in place. Cameras and other programs can still change them.

**Refresh** beside the camera selector rescans devices and reads current values. A browser may reset settings when it opens a stream. In that case, reapply the profile after the stream starts. Some drivers block control access during capture. webcamtuner cannot override exclusive access or alter a browser's own effects.

### Profiles and recovery

- Presets adjust controls relative to reported defaults and ranges. Try one, fine-tune the sliders and save the result under your own name. Warm and Cool use manual white balance when available.
- **Manage** imports JSON or opens a saved profile's rename, duplicate, export and delete menu. Loading a profile on a different camera matches control names, skips unavailable menu entries and adjusts numbers to valid steps and limits. Check the status message for changes.
- In **Settings**, choose a default profile for the selected camera or use its last applied profile. Launch and reconnect restoration are separate opt-in choices for the selected camera. The preferred camera is identified by serial number when available, otherwise by connection path. Cameras without serial numbers may need the same USB port.
- The curved arrow resets one control. **Reset all** asks for confirmation. **Undo** reverses the latest adjustment for the current selection. **Restore original** recalls writable values from the first successful read of that camera this session, before automatic restoration.
- Tray actions are available when enabled and supported by the desktop. Minimize to hide to tray. Closing the window quits. Start on login uses the XDG autostart directory.

![Compact controls](screenshots/webcamtuner-lens-compact.png)

### Preview and privacy

Preview starts off. Enabling it launches a separate OpenCV process. Choose a listed discrete resolution or Automatic. The readout shows actual delivered frame size and measured preview FPS. Mirroring affects only this preview. Turn preview off before opening the camera elsewhere if the driver permits only one stream. Hiding the preview panel also stops capture. No video is forwarded, recorded or uploaded. Frame data passes through local memory and pipes only.

### Troubleshooting

Run these commands as your desktop user. Replace the sample path with the node shown in the status bar.

```bash
v4l2-ctl --list-devices
v4l2-ctl -d /dev/video2 --list-ctrls-menus
v4l2-ctl -d /dev/video2 --get-ctrl=brightness
ls -l /dev/video2
```

- If permission is denied, check the desktop session's device ACLs and your distribution's video group policy. Avoid running the GUI as root.
- If the camera is busy, stop webcamtuner preview and refresh. Compare the commands above before and during the browser session to isolate driver restrictions.
- On Wayland or X11 Qt selects its platform automatically. If necessary, run `QT_QPA_PLATFORM=wayland webcamtuner` or `QT_QPA_PLATFORM=xcb webcamtuner` in the corresponding session.
- Settings default to `~/.config/webcamtuner/settings.json`, profiles to `~/.local/share/webcamtuner/profiles.json` and diagnostic logs to `~/.local/state/webcamtuner/app.log`. XDG overrides are honored. Invalid JSON files are moved aside with an invalid timestamp suffix.

## Development and distribution

On other Linux distributions, install v4l-utils, libudev, Python with venv, and Qt platform runtime libraries through your distribution. From the project root run the following.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install '.[preview,test]' build
python -m webcamtuner --demo
python -m pytest -q
python -m build
```

The build produces a wheel and source distribution in `dist/`. Install the wheel with pip inside a virtual environment. For example, run `python -m pip install 'dist/webcamtuner-1.0.1-py3-none-any.whl[preview]'`. The source ZIP also includes desktop integration scripts and screenshots. The wheel requires system v4l-utils for hardware operation.

The backend uses argument arrays and a single worker queue. It rechecks device identity before writes, applies auto modes before dependent controls and reads back the result. Demo and test backends need no physical camera. The test suite uses Qt's offscreen platform, mocked devices and a temporary command-line fixture.

For a hardware acceptance test, repeat the browser steps, verify values with the read command, save and reload a profile, reconnect the camera, and check that quitting leaves the current settings unchanged. Test reconnect restoration first with the option off, then with it enabled.
