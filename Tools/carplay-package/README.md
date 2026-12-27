# CarPlay cluster package for HMI+ 1.21

Builds an installable USB package for SEAT/CUPRA units with software **1988 or 1989**: the official HMI+ 1.21 Beta (USB53) plus the CarPlay cluster map from [upstream pull request #92](https://github.com/jilleb/lg-moi3-hmi-plus/pull/92).

> [!WARNING]
> **This 1.21 package hasn't been installed in a vehicle yet.** Its CarPlay worker is the one from this fork's [1.3 with CarPlay](https://github.com/JonaxScript/lg-moi3-hmi-plus/releases/tag/v1.3-carplay), whose CarPlay map works in a CUPRA Leon with software 1989. The package itself was tested with the real 1989 software in a virtual machine. Install and try the package only while parked.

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

**Update from other builds:** This fork's three packages, [1.3 with CarPlay](https://github.com/JonaxScript/lg-moi3-hmi-plus/releases/tag/v1.3-carplay), [1.21 with CarPlay](https://github.com/JonaxScript/lg-moi3-hmi-plus/releases/tag/v1.21-carplay) and [1.21 with hybrid mode](https://github.com/JonaxScript/lg-moi3-hmi-plus/releases/tag/v1.21-carplay-hybridmode), install over each other and over the official 1.21. This one doesn't contain the hybrid tile, so its place on Home stays empty after a change from there. From 1.3 you go back to the features of 1.21.

**Go back:** choose **Built-in navigation** as the source. To remove the package, use **Roll back** or **Uninstall** in HMI+. If the HMI doesn't start, the factory HMI returns after three failed starts, as in 1.21. `START_HERE.html` in the package describes the recovery stick.

**Report a problem:** choose **Export diagnostics to USB** in HMI+ with the stick inserted. Do it before you restart the infotainment, because the CarPlay logs are lost then. `HMI+/logs` then also contains:

- `hmiplus-carplay.log` and `hmiplus-carplay.log.first`: what the worker did, with the reason if it gave up
- `receiver.log`: what the receiver negotiated with the iPhone
- `display-*.json`, `udp6.txt`, `carplay-services.txt` and `carplay-smack.txt`: state of the display service, the map encoder and the services

Read them before sharing, because they can contain identifiers.

## What differs from 1.21 and from the pull request

The pull request targets the unreleased 1.3 sources. This branch starts from the 1.21 sources instead, because the released package can be rebuilt and compared file by file.

- **Settings:** the seven settings classes are ported to 1.21. "Reconnect CarPlay" finds the factory phone manager at run time, because the firmware's JAR isn't available to this build.
- **MU1989 loopback:** the worker tries `::1` and `127.0.0.1` for the display service. HMI+ 1.21 uses `::1` on 1988 and 1989.
- **Libraries:** curl 7.61.0 and json-c 0.12 are linked statically. The pull request uses the firmware's copies, which were compared on 1940 and 1988 only.
- **Takeover without the trace port:** the pull request waits for a text log of the map encoder on port 54321, over HTTP. On 1989 that port belongs to the trace daemon. It is closed unless tracing is switched on and speaks a binary protocol, so the takeover always failed and the native map stayed. The worker now checks the UDP socket of the map encoder instead. It exists exactly while the encoder transmits.
- **Logs:** the head unit stores no journal and sends the output of services to `/dev/null`. The worker and the receiver write their own logs in `/run`, limited in size.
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
| Zig 0.13.0, JDK 9 or later, Python 3.11 or later | |

The script checks the SHA-256 of all three downloads. The same inputs give the same ZIP.

```sh
python Tools/carplay-package/build.py --release-zip HMIPlus-1.21-USB53.zip --sources downloads \
  --zig zig --javac javac --out HMIPlus-1.21-CarPlay-USB.zip
```

## Test

```sh
python Tools/carplay-package/tests/run.py HMIPlus-1.21-CarPlay-USB.zip --jdk "$JAVA_HOME" --zig zig
```

This needs Docker with ARM64 emulation and takes about a minute. It tests the finished ZIP:

- The packaged settings classes write 16,200 CarPlay layouts, and the worker's own parser must read the same values.
- The package's installer stages the files under Python 2.7 and 3. Permissions and labels are checked.
- The user of the CarPlay service must be able to load the receiver although it can't enter the release folder.
- The packaged ARM64 programs run with glibc 2.23 against a simulated display service, iPhone and cluster: takeover, live layout change, wheel zoom, disconnect, reconnect, switching to the native map, a killed worker and a clean stop. Every takeover must decode without errors.

The simulation replaces the firmware check and the injection, since the firmware files aren't public. With `--firmware`, a folder or Docker volume with the file system of your own head unit, one drive also uses the factory display service instead of the simulated one.

### Check with the real 1989 software

The package also ran in an ARM64 virtual machine that started the original 1989 file systems with their own systemd, SMACK labels and rules. The firmware files and this setup aren't part of the repository. Results:

- Clean install, updates from the official 1.21 and changes between this fork's packages, rollback and the first uninstall step worked.
- The boot script started the worker. It loaded the receiver into the running factory CarPlay process and redirected all three calls. SMACK denied nothing that the worker needs.
- Inside that process, a session made with the factory library announced the second display, accepted the type-111 stream and decrypted it, once with AES and once with ChaCha20-Poly1305. The map took over the simulated cluster, decoded without errors and handed back to the native map afterwards. This ran against the factory display service and with port 54321 closed.

The CarPlay map with a real iPhone and cluster is confirmed for this fork's 1.3 with CarPlay, which contains the same worker files. **Still open:** this package in a car, and steering wheel zoom and layout changes with a real iPhone.

## Credits

- [jilleb](https://github.com/jilleb/lg-moi3-hmi-plus): HMI+
- [keepdying](https://github.com/jilleb/lg-moi3-hmi-plus/pull/92): the CarPlay cluster worker and its settings
- [aslaniar](https://github.com/aslaniar/mib3-carplay-cluster): receiver, RTP sender and wheel input
- [blc1996](https://github.com/blc1996/mib3-carplay-cluster): frame pacing and cluster handover
- lonsdaleite: MU1989 files and hashes for the receiver profile
- [lipedesign](https://github.com/lipedesign/mib3-moi3-altscreen): the idea of a local display service mock

License texts are in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). The HMI+ license in the repository root allows modified versions in GitHub forks and no sale.
