# Repository

[https://xnestya.github.io/spatialvision/](https://xnestya.github.io/spatialvision/)

## Spatial Vision

Spatial audio and HDR analysis tools for Kodi. While your video plays, a real-time 3D scene shows where each sound is and how loud, and the HDR picture is measured: brightness, colours and more. Everything can also be opened in a web browser, on a tablet, a phone or a computer of your network.

**Requires** a system with a spatial audio engine:

- **CoreELEC**: the [p3i T5 build](https://github.com/pannal/CoreELEC) or later.
- **LibreELEC**: the [Omniphony engine for LibreELEC x86_64 by frodo19](https://github.com/frodo19/omniphony-libreelec).

### Immersive 3D audio

An immersive 3D audio scene: the sound objects move around and above the listener. The 7.1.4 layout is shown as a demonstration: you can choose your own speaker configuration.

![Spatial Vision: an immersive 3D audio scene, 7.1.4](pictures/spatial-vision-3d-scene.gif)

### Binaural view

A 3D scene designed for headphones: the sounds are placed around the listener's head. It appears by itself when binaural rendering for headphones is on in Kodi.

![Spatial Vision: the binaural view](pictures/spatial-vision-binaural-3d-view.gif)

### HDR heatmap

The brightness of the HDR picture in real time, in nits, with its peak and its average. Wide gamut and measuring tools are also included: waveform, RGB parade, vectorscope, histogram, CIE diagram and brightness curve.

![Spatial Vision: the HDR heatmap](pictures/spatial-vision-hdr-heatmap.gif)

### Web interface

Sound, picture and playback info in one place, with views of your own: choose the modules, move and resize them.

![Spatial Vision: the HDR dashboard in the web interface](pictures/spatial-vision-web-dashboard.gif)

## Install

1. In Kodi, open **Settings › System › Add-ons** and turn on **Unknown sources**.
2. Open **Settings › File manager › Add source** and enter `https://xnestya.github.io/spatialvision/`
3. Open **Add-ons › Install from zip file** and choose that source, then `repository.nestya-1.0.1.zip`.
4. Open **Install from repository › Nestya Repository › Services › Spatial Vision** and install it.

Updates then arrive by themselves.

### LibreELEC (x86_64)

LibreELEC has no spatial audio engine of its own. The one by frodo19 (Omniphony, the Dolby and DTS decoder bridges and omniphony-helper) is here: [omniphony-libreelec v0.7.0](https://github.com/frodo19/omniphony-libreelec/releases/tag/v0.7.0)

1. Download `omniphony-x86_64-libreelec.tar.gz` and copy it to `/storage` on the device.
2. Run `cd /storage && tar xzf omniphony-x86_64-libreelec.tar.gz`
3. Run `ls -l /storage/omniphony/omniphony-helper`: it should print one line.
4. Install Spatial Vision as above, then restart Kodi.

## Contributors

- [frodo19](https://github.com/frodo19): LibreELEC support

## Source code

The code is in [source/service.spatialvision](source/service.spatialvision). It is the same as in the zip that Kodi installs, which also has the pictures the add-on draws with.

## Licence

[GPL-3.0-or-later](LICENSE). The logos of the sound formats are trademarks of their owners and are shown only to name the format being played. Spatial Vision is not made, endorsed or sponsored by these companies.
