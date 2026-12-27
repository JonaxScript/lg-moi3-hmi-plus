# HMI+ 1.3 development + CarPlay cluster, fork build

Unofficial build of a GitHub fork. HMI+ 1.3 is not released yet, so this is not the 1.3 that upstream will publish. Please do not report problems with it to the HMI+ project.

- The worker checks the map encoder itself before it takes over the cluster. The pull request waits for a log port that is closed on software 1989. The CarPlay map was confirmed in a car with software 1989. Diagnostics also save logs of the CarPlay map, because the head unit keeps none.
- All HMI+ classes and texts are built from the public 1.3 sources (branch v1.3, "through USB78"). New for the driver: launch timer tile, standard, ring and bar instruments, optional signal colours, instant consumption, real vehicle speed, kW or hp, choice of the speed source, Danish, French, Croatian, Romanian and Russian.
- Shows the CarPlay navigation map in the instrument cluster. The worker is upstream pull request #92 by keepdying, taken from its commit dd5abd8 with the MU1989 receiver profile, with the corrections of this fork.
- Fixed compared with the pull request: the CarPlay service may not open the release folder, so the receiver library is loaded from another folder. The settings view no longer rebuilds itself on every tick.
- Not included, because their installer part is not public: import and export of start screens, skin images and sound files. Their settings stay hidden. Colours, tiles and all other settings work without it.
- Installer, native Android Auto parts, patched factory classes and artwork are those of the official 1.21 Beta USB53. That Android Auto part already contains the 1.3 correction for a new route.
- The package installs on MU1988 and MU1989 only. To return to 1.21, use Roll back or install one of this fork's 1.21 packages. The official 1.21 does not install over this one.

