# Repository

[https://xnestya.github.io/spatialvision/](https://xnestya.github.io/spatialvision/)

## Spatial Vision

A real-time 3D scene of the sound: where each sound object is, and how loud, while your video plays. It can also be opened in a web browser, on a tablet, a phone or a computer of your network.

**Requires** CoreELEC, in a version that includes a spatial audio engine: the [p3i T5 build](https://github.com/pannal/CoreELEC) or later.

### Immersive 3D audio

An immersive 3D audio scene: the sound objects move around and above the listener. The 7.1.4 layout is shown as a demonstration: you can choose your own speaker configuration.

![Spatial Vision: an immersive 3D audio scene, 7.1.4](pictures/spatial-vision-3d-scene.gif)

### 2D multichannel audio

A 2D multichannel audio scene: the heatmap shows on the floor where the sound is loud.

![Spatial Vision: a 2D multichannel audio scene, 7.1](pictures/spatial-vision-heatmap.gif)

## Install

1. In Kodi, open **Settings › System › Add-ons** and turn on **Unknown sources**.
2. Open **Settings › File manager › Add source** and enter `https://xnestya.github.io/spatialvision/`
3. Open **Add-ons › Install from zip file** and choose that source, then `repository.nestya-1.0.1.zip`.
4. Open **Install from repository › Nestya Repository › Services › Spatial Vision** and install it.

Updates then arrive by themselves.

## Source code

The code is in [source/service.spatialvision](source/service.spatialvision). It is the same as in the zip that Kodi installs, which also has the pictures the add-on draws with.

## Licence

[GPL-3.0-or-later](LICENSE). The logos of the sound formats are trademarks of their owners and are shown only to name the format being played. Spatial Vision is not made, endorsed or sponsored by these companies.
