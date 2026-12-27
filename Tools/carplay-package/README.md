# CarPlay cluster and hybrid tile package for HMI+ 1.21

Builds an installable USB package for SEAT/CUPRA units with software **1988 or 1989**: the official HMI+ 1.21 Beta (USB53) plus

- the CarPlay cluster map from [upstream pull request #92](https://github.com/jilleb/lg-moi3-hmi-plus/pull/92),
- a home screen tile for plug-in hybrids, as requested in [upstream issue #76](https://github.com/jilleb/lg-moi3-hmi-plus/issues/76).

> [!WARNING]
> **This package and its hybrid tile haven't been tested in a vehicle yet.** Its CarPlay worker is the one from this fork's [1.3 build cp2](https://github.com/JonaxScript/lg-moi3-hmi-plus/releases/tag/v1.3-carplay), whose CarPlay map works in a CUPRA Leon with software 1989. The package itself was tested with the real 1989 software in a virtual machine. Don't use the 1.21 builds cp1 to cp3: their CarPlay map never appears on 1989. Install and try the package only while parked.

This is an unofficial build. Please don't report problems with it to the HMI+ project.

## Install

1. Extract the ZIP to the root of a FAT32 USB stick. Remove other update sticks from the car.
2. Park, keep the ignition on and disconnect the phone.
3. Start the package the same way as an official HMI+ release: from the infotainment system's **Software update**, or with an installed HMI+ from **HMI+ → Updates & information**.
4. Read `HMI+/result.txt` on the stick, or the message on the screen. Then restart the infotainment system completely.
5. Open **System settings → HMI+ → Navigation & maps → Cluster map source** and choose **Apple CarPlay**.
6. Connect the iPhone and start navigation in an app that supports a second CarPlay map. Apple Maps is the first one to try. If the iPhone was already connected in step 5, use **Reconnect CarPlay** in the CarPlay settings: the second map is negotiated only when a session starts.
7. Switch the instrument cluster to its map view.

If **Apple CarPlay** is missing in step 5, the CarPlay files in the car don't match a known version and the worker stayed off. Android Auto and everything else keep working.

**Update from other builds:** this build, cp5, installs over the official 1.21, over all 1.21 builds of this fork and over its 1.3 builds up to cp2. From a 1.3 build you go back to the features of 1.21.

**Go back:** choose **Built-in navigation** as the source. To remove the package, use **Roll back** or **Uninstall** in HMI+. If the HMI doesn't start, the factory HMI returns after three failed starts, as in 1.21. `START_HERE.html` in the package describes the recovery stick.

**Report a problem:** choose **Export diagnostics to USB** in HMI+ with the stick inserted. Do it before you restart the infotainment, because the CarPlay logs are lost then. `HMI+/logs` then also contains:

- `hmiplus-carplay.log` and `hmiplus-carplay.log.first`: what the worker did, with the reason if it gave up
- `receiver.log`: what the receiver negotiated with the iPhone
- `display-*.json`, `udp6.txt`, `carplay-services.txt` and `carplay-smack.txt`: state of the display service, the map encoder and the services

Read them before sharing, because they can contain identifiers.

## Hybrid tile

Long-press a tile on the home screen and choose **Hybrid mode**. The tile is offered on plug-in hybrids only: it follows the same vehicle setting as the factory's own **Hybrid** tile. That one stays available; it has the recuperation settings.

![Tile picker with the Hybrid mode tile](../../images/hybrid-picker.png)

| Page | Content |
| --- | --- |
| Drive mode | Battery charge and target, one tap for **E-Mode**, **Hybrid**, **Hold** or a target of 15, 35, 55, 75 or 100 %, and **Remember** |
| Charging | Battery charge, and maximum or reduced AC charging current |

![Drive mode page with E-Mode, with Hold, and with a target of 75 % that is remembered](../../images/hybrid-drive.png)

![Charging page with maximum and with reduced AC charging current](../../images/hybrid-charging.png)

The pictures show the original HMI with a simulated car.

- **Targets:** the car only knows these five. The tile sends the same requests as the factory screen, one step at a time, and waits for the car's answer after each one. It stops if the car doesn't answer or the target moves the wrong way.
- **Remember** is off by default. It stores the last choice that the car confirmed. After the next start, the tile sets it once, as soon as the car moves. If you choose something yourself first, it does nothing.
- **Engine start:** hybrid mode, or a target above the present charge, can start the combustion engine. That's why nothing is restored while the car stands still.
- **Charging current:** the car stores this setting itself, so the tile has nothing to remember.
- Hide single pages in **System settings → HMI+ → Display & tiles**, as for the other tiles.

![Switches for the two hybrid pages in the HMI+ settings](../../images/hybrid-settings.png)

## What differs from 1.21 and from the pull request

The pull request targets the unreleased 1.3 sources. This branch starts from the 1.21 sources instead, because the released package can be rebuilt and compared file by file.

- **Settings:** the seven settings classes are ported to 1.21. "Reconnect CarPlay" finds the factory phone manager at run time.
- **Hybrid tile:** eight new classes, and small additions to eight existing ones that list the tiles and their pages.
- **MU1989 loopback:** the worker tries `::1` and `127.0.0.1` for the display service. HMI+ 1.21 uses `::1` on 1988 and 1989.
- **Libraries:** curl 7.61.0 and json-c 0.12 are linked statically. The pull request uses the firmware's copies, which were compared on 1940 and 1988 only.
- **Takeover without the trace port (new since cp4):** the pull request waits for a text log of the map encoder on port 54321, over HTTP. On 1989 that port belongs to the trace daemon. It is closed unless tracing is switched on and speaks a binary protocol, so the takeover always failed and the native map stayed. The worker now checks the UDP socket of the map encoder instead. It exists exactly while the encoder transmits.
- **Logs (new since cp4):** the head unit stores no journal and sends the output of services to `/dev/null`. The worker and the receiver write their own logs in `/run`, limited in size.
- **Receiver library:** the CarPlay service may not enter the release folder, because the installer creates it with mode 0700 and the SMACK label `hmi::app`. The worker copies the library to `/run` once per boot and loads it from there.
- **Wheel zoom:** a step is no longer lost when the CarPlay service restarts.
- **Installer:** it sets the execute permission and SMACK label of the worker, and diagnostics save its logs.

`build.py` fails if any other file of the official package changes.

## Build

| Input | Source |
| --- | --- |
| HMI+ 1.21 Beta USB53 ZIP | [Official release](https://github.com/jilleb/lg-moi3-hmi-plus/releases/tag/v1.21beta) |
| `curl-7.61.0.tar.gz` | [curl.se](https://curl.se/download/curl-7.61.0.tar.gz) |
| `json-c-0.12.tar.gz` | [json-c releases](https://s3.amazonaws.com/json-c_releases/releases/json-c-0.12.tar.gz) |
| Folder with the JARs of the head unit: `/vw/hmi/jar`, `/vw/hmi/lib` and `/lge/hmi/jar` | Your own unit or your own update files |
| Zig 0.13.0, JDK 9 or later, Python 3.11 or later | |

The script checks the SHA-256 of all three downloads and of the main HMI JAR, which is the same in 1988 and 1989. It only compiles against the JARs of the head unit and checks that every class, field and method in use exists there. Nothing from them ends up in the package. The same inputs give the same ZIP.

```sh
python Tools/carplay-package/build.py --release-zip HMIPlus-1.21-USB53.zip --sources downloads \
  --supplier head-unit-jars --zig zig --javac javac --out HMIPlus-1.21-CarPlay-Hybridmode-cp5-USB.zip
```

## Test

```sh
python Tools/carplay-package/tests/run.py HMIPlus-1.21-CarPlay-Hybridmode-cp5-USB.zip --jdk "$JAVA_HOME" --zig zig
```

This needs Docker with ARM64 emulation and takes about a minute. It tests the finished ZIP:

- The packaged settings classes write 16,200 CarPlay layouts, and the worker's own parser must read the same values.
- The hybrid tile's sequences and its memory run against a simulated car in more than 6,000 cases: late, missing and unexpected answers, a driver who intervenes, and restarts. The tests count every request.
- The package's installer stages the files under Python 2.7 and 3. Permissions and labels are checked.
- The user of the CarPlay service must be able to load the receiver although it can't enter the release folder.
- The packaged ARM64 programs run with glibc 2.23 against a simulated display service, iPhone and cluster: takeover, live layout change, wheel zoom, disconnect, reconnect, switching to the native map, a killed worker and a clean stop. Every takeover must decode without errors.

The simulation replaces the firmware check and the injection, since the firmware files aren't public. With `--firmware`, a folder or Docker volume with the file system of your own head unit, one drive also uses the factory display service instead of the simulated one.

### Check with the real 1989 software

Builds cp2 to cp5 were installed in an ARM64 virtual machine that started the original 1989 file systems with their own systemd, SMACK labels and rules. The firmware files and this setup aren't part of the repository. Results:

- Clean install, updates from the official 1.21 and between the 1.21 builds, rollback and the first uninstall step worked. Build cp5 was also installed over the 1.3 build cp2, rolled back to it and installed again.
- With cp2 and cp4, the boot script started the worker. It loaded the receiver into the running factory CarPlay process and redirected all three calls. SMACK denied nothing that the worker needs.
- Inside that process, a session made with the factory library announced the second display, accepted the type-111 stream and decrypted it, once with AES and once with ChaCha20-Poly1305. The map took over the simulated cluster, decoded without errors and handed back to the native map afterwards. With cp4 this ran against the factory display service and with port 54321 closed. The CarPlay files of cp5 are byte-identical to those of cp4.

The hybrid tile ran in the original 1989 HMI software with a simulated car. Its files are the same in cp3 and cp5:

- The tile picker offers it for a plug-in hybrid, and doesn't for a car with only a combustion engine. Its layout was checked in eight of the nine places on the home screen.
- Drive modes, targets and the charging current send the expected requests. The tile shows the car's answer, and says so if the car doesn't confirm a change.
- After a restart, "Remember" sent nothing while the car stood still. It then set the stored target once, when the car moved.
- Without battery control, the tile dims the targets and gives the reason.

The CarPlay map with a real iPhone and cluster is confirmed for the 1.3 build cp2, which contains the same worker files. **Still open:** this package in a car, steering wheel zoom and layout changes with a real iPhone, and for the hybrid tile how a real car answers and how long it takes.

## Credits

- [jilleb](https://github.com/jilleb/lg-moi3-hmi-plus): HMI+
- [keepdying](https://github.com/jilleb/lg-moi3-hmi-plus/pull/92): the CarPlay cluster worker and its settings
- [aslaniar](https://github.com/aslaniar/mib3-carplay-cluster): receiver, RTP sender and wheel input
- [blc1996](https://github.com/blc1996/mib3-carplay-cluster): frame pacing and cluster handover
- lonsdaleite: MU1989 files and hashes for the receiver profile
- [lipedesign](https://github.com/lipedesign/mib3-moi3-altscreen): the idea of a local display service mock
- windowslucker1121: work on the hybrid modes in [upstream issue #62](https://github.com/jilleb/lg-moi3-hmi-plus/issues/62), used as a reference for the hybrid tile

License texts are in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). The HMI+ license in the repository root allows modified versions in GitHub forks and no sale.
