# HMI+ 1.3 development + CarPlay cluster, fork build cp2

Unofficial build of a GitHub fork. HMI+ 1.3 is not released yet, so this is not the 1.3 that upstream will publish. Please do not report problems with it to the HMI+ project.

- New in cp2: the CarPlay map did not appear in the first car test of cp1. The worker waited for a log port that is closed on software 1989 and speaks another protocol. It now checks the map encoder itself. Diagnostics also save logs of the CarPlay map, because the head unit keeps none.
- All HMI+ classes and texts are built from the public 1.3 sources (branch v1.3, "through USB78"). New for the driver: launch timer tile, standard, ring and bar instruments, optional signal colours, instant consumption, real vehicle speed, kW or hp, choice of the speed source, Danish, French, Croatian, Romanian and Russian.
- Shows the CarPlay navigation map in the instrument cluster. The worker is upstream pull request #92 by keepdying, taken from its commit dd5abd8 with the MU1989 receiver profile, with the corrections of the fork's 1.21 build cp2.
- Fixed compared with the pull request: the CarPlay service may not open the release folder, so the receiver library is loaded from another folder. The settings view no longer rebuilds itself on every tick.
- Not included, because their installer part is not public: import and export of start screens, skin images and sound files. Their settings stay hidden. Colours, tiles and all other settings work without it.
- Installer, native Android Auto parts, patched factory classes and artwork are those of the official 1.21 Beta USB53. That Android Auto part already contains the 1.3 correction for a new route.
- The package installs on MU1988 and MU1989 only. To return to 1.21, use Roll back or uninstall first: a 1.21 package does not install over this one.

