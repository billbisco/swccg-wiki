#!/usr/bin/env python3
"""work#443 R1/AC7: record each rendition's pixel size in chrome/card-image-pilot.json.

Set-table thumbnails and CardLink hovers swap to the reader's saved rendition in the
browser. MediaWiki never scales a thumbnail above the original's width, so the
browser needs each file's width and height to build the same thumbnail URLs and
srcset that MediaWiki would. Re-run after rebuilding the manifest.

Usage: python3 -I tools/card_image_dims.py chrome/card-image-pilot.json
Read-only against the wiki (imageinfo, 50 files per request).
"""
import json
import sys
import time
import urllib.parse
import urllib.request

API = "https://swccg.com/wiki/api.php"


def imageinfo(titles):
    query = urllib.parse.urlencode({"action": "query", "titles": "|".join(titles), "prop": "imageinfo",
                                    "iiprop": "size", "format": "json", "formatversion": "2"})
    request = urllib.request.Request(API + "?" + query, headers={"User-Agent": "swccg-wiki-tools/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = json.load(response)
    out = {}
    for page in data["query"]["pages"]:
        if page.get("imageinfo"):
            info = page["imageinfo"][0]
            out[page["title"][5:].replace(" ", "_")] = (info["width"], info["height"])
    return out


def main(path):
    with open(path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    renditions = [r for card in manifest["cards"].values() for r in card["renditions"]]
    names = sorted({r["file"].replace(" ", "_") for r in renditions})
    sizes = {}
    for start in range(0, len(names), 50):
        sizes.update(imageinfo(["File:" + n for n in names[start:start + 50]]))
        time.sleep(0.5)
    missing = 0
    for rendition in renditions:
        size = sizes.get(rendition["file"].replace(" ", "_"))
        if size:
            rendition["width"], rendition["height"] = size
        else:
            missing += 1
            rendition.pop("width", None)
            rendition.pop("height", None)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(manifest, indent=2, ensure_ascii=True) + "\n")
    print(f"{len(renditions)} renditions, {len(renditions) - missing} sized, {missing} without a wiki file")


if __name__ == "__main__":
    main(sys.argv[1])
