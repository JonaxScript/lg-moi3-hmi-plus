# CarPlay cluster package for HMI+ 1.3

Builds an installable USB package for SEAT/CUPRA units with software **1988 or 1989** from the public HMI+ 1.3 development sources, with the CarPlay cluster map from [upstream pull request #92](https://github.com/jilleb/lg-moi3-hmi-plus/pull/92).

> [!WARNING]
> **Not tested in a vehicle, and not the official 1.3.** Upstream has published the 1.3 sources but no 1.3 package. This build was tested with the real 1989 software in a virtual machine, but not with a real iPhone, cluster or car. Install and try the package only while parked. When the official 1.3 supports your unit, use that one.

This is an unofficial build. Please don't report problems with it to the HMI+ project.

## Install

1. Extract the ZIP to the root of a FAT32 USB stick. Remove other update sticks from the car.
2. Park, keep the ignition on and disconnect the phone.
3. Start the package the same way as an official HMI+ release: from the infotainment system's **Software update**, or with an installed HMI+ from **HMI+ → Updates & information**.
4. Read `HMI+/result.txt` on the stick, or the message on the screen. Then restart the infotainment system completely.
5. Open **System settings → HMI+ → Navigation & maps → Cluster map source** and choose **Apple CarPlay**.
6. Connect the iPhone and start navigation in an app that supports a second CarPlay map. Apple Maps is the first one to try.

If **Apple CarPlay** is missing in step 5, the CarPlay files in the car don't match a known version and the worker stayed off. Android Auto and everything else keep working.

**Go back:** choose **Built-in navigation** as the source. To remove the package, use **Roll back** or **Uninstall** in HMI+. A 1.21 package doesn't install over this one, because its sequence number is lower. If the HMI doesn't start, the factory HMI returns after three failed starts, as in 1.21. `START_HERE.html` in the package describes the recovery stick.

**Report a problem:** run **Diagnostics** in HMI+ with the stick inserted. `HMI+/logs` then also contains `hmiplus-carplay-cluster.log` and `carplay.log`. Read them before sharing, because they can contain device names and identifiers.

## Where the parts come from

| Part | Origin |
| --- | --- |
| All HMI+ classes and texts | This branch: upstream `v1.3` ("through USB78") and pull request #92 |
| CarPlay worker | Pull request #92 at `dd5abd8`, with the fixes listed below |
| Installer, native Android Auto parts, artwork, signal tables | Official [HMI+ 1.21 Beta USB53](https://github.com/jilleb/lg-moi3-hmi-plus/releases/tag/v1.21beta) |
| 22 patched factory classes | Official 1.21 package. Upstream publishes no source for them. Every call between them and the 1.3 classes still resolves |

Modules whose classes didn't change in 1.3 stay byte-identical to 1.21. `build.py` fails if any other file of the official package changes, if a class has no module, or if a reference to HMI+ or factory code doesn't resolve.

### Not included

Upstream's 1.3 installer isn't public. These settings need it and stay hidden here:

- import and export of the start screen
- import and export of skin images
- import and restore of welcome and goodbye sound files. The switches for these sounds work as in 1.21.
- the CarPlay receiver trial. The CarPlay map source replaces it.

### Differences from the pull request

- **Receiver library:** the CarPlay service may not enter the release folder, because the installer creates it with mode 0700 and the SMACK label `hmi::app`. The worker copies the library to `/run` once per boot and loads it from there.
- **MU1989 loopback:** the worker tries `127.0.0.1` and `::1` for the display service. HMI+ uses `::1` on 1988 and 1989.
- **Libraries:** curl 7.61.0 and json-c 0.12 are linked statically. The pull request uses the firmware's copies, which were compared on 1940 and 1988 only.
- **Wheel zoom:** a step is no longer lost when the CarPlay service restarts.
- **Settings view:** it compared two different counters and rebuilt itself on every tick. It also shows the CarPlay choice as soon as the worker is ready, without reopening the page.
- **Installer:** it sets the execute permission and SMACK label of the worker, and diagnostics save its log.

## Build

| Input | Source |
| --- | --- |
| HMI+ 1.21 Beta USB53 ZIP | [Official release](https://github.com/jilleb/lg-moi3-hmi-plus/releases/tag/v1.21beta) |
| `curl-7.61.0.tar.gz` | [curl.se](https://curl.se/download/curl-7.61.0.tar.gz) |
| `json-c-0.12.tar.gz` | [json-c releases](https://s3.amazonaws.com/json-c_releases/releases/json-c-0.12.tar.gz) |
| Folder with the HMI JARs of your own unit | `vw/hmi/jar`, `vw/hmi/lib` and `lge/hmi/jar` of software 1988 or 1989. Not part of this repository |
| Zig 0.13.0, JDK 21, Python 3.11 or later | |

The script checks the SHA-256 of the three downloads and of the main HMI JAR. The JARs are only read, and nothing from them goes into the package. The same inputs give the same ZIP.

```sh
python Tools/carplay-package/build.py --release-zip HMIPlus-1.21-USB53.zip --sources downloads --supplier hmi-jars \
  --zig zig --javac javac --out HMIPlus-1.3-CarPlay-cp1-USB.zip
```

## Test

```sh
python Tools/carplay-package/tests/run.py HMIPlus-1.3-CarPlay-cp1-USB.zip --supplier hmi-jars --jdk "$JAVA_HOME" --zig zig
```

This needs Docker with ARM64 emulation and takes about two minutes. It tests the finished ZIP:

- The 1.3 classes load the signal tables, icons and dial faces that come from 1.21.
- The packaged settings classes write 16,200 CarPlay layouts, and the worker's own parser must read the same values.
- The package's installer stages the files under Python 2.7 and 3. Permissions and labels are checked.
- The user of the CarPlay service must be able to load the receiver although it can't enter the release folder.
- The packaged ARM64 programs run with glibc 2.23 against a simulated display service, iPhone and cluster: takeover, live layout change, wheel zoom, disconnect, reconnect, switching to the native map, a killed worker and a clean stop. Every takeover must decode without errors.

The simulation replaces the firmware check and the injection, since the firmware files aren't public.

### Check with the real 1989 software

Build cp1 also ran with the original 1989 file systems. The firmware files and this setup aren't part of the repository. Results:

- **Head unit's own Java (ARM64):** the package's `validate.sh` accepted all 22 modules with full bytecode verification.
- **Installer, in a virtual machine:** updates from the official 1.21 and from this fork's 1.21 build cp3 worked, as did rollback, a second installation and the first uninstall step, which restored the factory start scripts. An older package was refused.
- **CarPlay, in the same virtual machine** with the firmware's own systemd, SMACK labels and rules: the worker loaded the receiver into the running factory CarPlay process and redirected all three calls. A session made with the factory library announced the second display, accepted the type-111 stream and decrypted it, once with AES and once with ChaCha20-Poly1305. The map took over the simulated cluster and handed back to the native map afterwards.
- **User interface:** the real HMI ran with simulated vehicle services. The HMI+ pages, the choice of the map source, the CarPlay settings, the ring theme and the Boost, Launch timer and Signal Scope tiles worked in German. The CarPlay map then appeared in the simulated cluster. Without a car, the tiles show no values.

**Still open:** a real iPhone with Apple's authentication, the commands sent back to it (keyframe, zoom, layout), the real cluster, the vehicle data of the new tiles and the timing in the car.

## Credits

- [jilleb](https://github.com/jilleb/lg-moi3-hmi-plus): HMI+
- [keepdying](https://github.com/jilleb/lg-moi3-hmi-plus/pull/92): the CarPlay cluster worker and its settings
- [aslaniar](https://github.com/aslaniar/mib3-carplay-cluster): receiver, RTP sender and wheel input
- [blc1996](https://github.com/blc1996/mib3-carplay-cluster): frame pacing and cluster handover
- lonsdaleite: MU1989 files and hashes for the receiver profile
- [lipedesign](https://github.com/lipedesign/mib3-moi3-altscreen): the idea of a local display service mock

License texts are in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). The HMI+ license in the repository root allows modified versions in GitHub forks and no sale.
