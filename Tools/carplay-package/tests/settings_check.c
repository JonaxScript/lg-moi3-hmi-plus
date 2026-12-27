/* Reads the scenes written by CarplaySettingsCheck with the worker's own parser. Run in an empty directory. */
#define CP_SETTINGS "."
#include "../../moi3-carplay-cluster/settings.h"

static void put(const char *path, const char *text)
{
    FILE *f = fopen(path, "w");
    if (!f || fputs(text, f) < 0 || fclose(f)) { perror(path); exit(1); }
}

int main(int argc, char **argv)
{
    static char data[8 << 20];
    FILE *f = argc == 2 ? fopen(argv[1], "rb") : NULL;
    if (!f) return 2;
    size_t size = fread(data, 1, sizeof(data), f), at = 0;
    int cases = 0;
    while (at < size) {
        const char *expected = data + at, *text = expected + strlen(expected) + 1;
        struct cp_display d;
        char got[256];
        put(SETTINGS, text);
        if (display_settings(&d)) { printf("REFUSED %s\n%s", expected, text); return 1; }
        snprintf(got, sizeof(got), "%d %d %d %d %d %s", d.area, d.custom.left, d.custom.top, d.custom.width, d.custom.height, d.url);
        if (strcmp(got, expected)) { printf("EXPECTED %s\nGOT      %s\n", expected, got); return 1; }
        at = text + strlen(text) + 1 - data;
        cases++;
    }
    static const char *const sources[] = {"native_navigation", "android_auto", "carplay"};
    for (int c = 0; c < 3; c++) for (int t = 0; t < 2; t++) {
        char text[128], legacy[128];
        struct selection wanted;
        snprintf(text, sizeof(text), "cluster=%s\nnavigation_tile=%s\n", sources[c], sources[t]);
        put(SELECTION, text);
        if (selection(&wanted) || (int)wanted.cluster != c || (int)wanted.tile != t || project(wanted)) return 1;
        snprintf(text, sizeof(text), "cluster=%s\nnavigation_tile=%s\n", sources[c == 1], sources[t]);
        if (read_text(SOURCES, legacy, sizeof(legacy)) || strcmp(text, legacy)) { printf("PROJECT %s", legacy); return 1; }
    }
    static const char *const bad[] = {"", "x", "center=1\n", "center=1\npreset=5\ninsets=0,0,0,0\nscene=map,top,u,u,u\n",
        "center=1\npreset=1\ninsets=240,240,0,0\nscene=map,top,u,u,u\n", "center=1\npreset=1\ninsets=0,0,0,0\nscene=map,top,u,u,x\n",
        "center=1\npreset=1\ninsets=0,0,0,0\nscene=map,top,u,u,u\nextra=1\n"};
    for (size_t i = 0; i < sizeof(bad) / sizeof(*bad); i++) {
        struct cp_display d;
        put(SETTINGS, bad[i]);
        if (!display_settings(&d)) { printf("ACCEPTED %s", bad[i]); return 1; }
    }
    printf("SETTINGS_PARSER_OK %d scenes\n", cases);
    return 0;
}
