# HMI+ 1.21 Beta + CarPlay cluster, fork build cp4

Unofficial build of a GitHub fork. Please do not report problems with it to the HMI+ project.

- Shows the CarPlay navigation map in the instrument cluster. The worker is upstream pull request #92 by keepdying, taken from its commit dd5abd8 with the MU1989 receiver profile.
- Adds Apple CarPlay to HMI+ → Navigation & maps → Cluster map source, with a CarPlay settings page. Android Auto cluster options moved to their own page.
- The worker checks the exact CarPlay files of MU1940, MU1988 or MU1989 at every start and stays off on anything else. The package itself installs on MU1988 and MU1989 only, like 1.21.
- The worker also finds the car's display service on the IPv6 loopback address that HMI+ 1.21 uses. It brings its own copies of curl and json-c, so it does not depend on the library versions in the firmware.
- New in cp4: on software 1989 the CarPlay map never replaced the native map. The worker waited for a log port that is closed there and speaks another protocol. It now checks the map encoder itself. The same worker was confirmed in a car with software 1989.
- cp4 does not contain the hybrid tile of cp3. An update from cp3 removes it.
- Fixed in cp2: the CarPlay service could not open the receiver library in the release folder, so the CarPlay map never appeared with cp1. The worker now loads it from a folder that this service may read.
- Diagnostics also save logs of the CarPlay map, because the head unit keeps none. Read them before you share them.
- Everything else is unchanged from the official 1.21 Beta USB53.

