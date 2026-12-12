# DirBlur2: how the directional blur works

## TL;DR

DirBlur2 blurs each output pixel as the plain mean of point samples of the Source, taken one way only from the pixel: along a fixed direction (Linear), towards a centre (Zoom), or along an arc around a centre (Radial). Quality renders that blur on a copy of the Source made Quality times smaller and scales the result back up. DirBlur2Bare is the same blur without that shrink, and only divides Length and Center.

## Summary

The plug-in renders each pixel of the output independently. It first works out the settings that every pixel shares: the type, the number of samples, the spacing of the samples, and the centre or direction. All of these are in pixels of the image actually being rendered, so they take the render scale, the pixel aspect ratio of the Source and the Quality divisor into account. For each pixel it then lists the positions of its samples. Every position is rounded to the nearest pixel of the Source, and the values read there are added up. The sum is divided by the number of samples. Every sample has the same weight: there is no filtering and no interpolation, only nearest-pixel reads.

The three types differ only in where the samples go. Linear steps from the pixel against a direction given by Angle, or by Center and Target. Zoom steps along the ray from the pixel towards the centre, and never goes past the centre. With a negative Length it steps away from the centre instead. Radial turns the pixel around the centre, so that its samples lie on the circle through the pixel. With a negative Length it turns clockwise. Pixel Aspect stretches the geometry horizontally: the blur is done as if the pixels were that many times wider than high.

Zoom has two extra controls. Pixel Offset makes the first samples of each pixel black, or, when negative, adds samples before the pixel. Holdout leaves out the samples that fall on pixels where a chosen channel of the Source is not zero, and walks on to replace them. The divisor stays the same in both cases, so a negative Pixel Offset can brighten the image.

Quality above 1 trades sharpness for speed. The plug-in averages the Source over boxes of $q \times q$ pixels, where $q$ is the whole part of Quality. It blurs that small image with Length and Center divided by $q$, and enlarges the result bilinearly. Pixel centres are kept aligned at every step, so the blur does not move when Quality changes. The region of definition grows the Source by the reach of the samples, and the regions of interest ask the host for the pixels those samples can read.

## Introduction

This document follows the code in the order it runs. The parameters section comes first, because every later stage reads them. Next come the shared settings, computed once per render: this is where the render scale, the pixel aspect ratio and Quality turn the parameters into pixel units. The three geometry sections, Linear, Zoom and Radial, follow. They describe where the samples of one pixel fall, and they are the heart of the algorithm. Then come Zoom's Pixel Offset and Holdout, which change which samples count. Quality is explained after the geometry, because it reuses the whole blur on a smaller image. The regions of definition and of interest close the pipeline: they tell the host what the plug-in writes and what it reads. The last sections cover the edge cases, the cost and the known differences from the reference host's node, so that a reader can tell intended behaviour from accident.

The pipeline of one render, from the parameters to the output pixels, is:

```mermaid
flowchart TD
    P[Parameters] --> S["blurSettings(): samples, spacing, centre or direction"]
    S --> Q{Quality q > 1<br/>and not the bare op?}
    Q -- no --> B["multiThreadProcessImages(): for each pixel, smear()"]
    Q -- yes --> SH["shrinkSource(): box means of q × q pixels"]
    SH --> BS["the same blur on the small image"]
    BS --> UP["enlargeRow(): bilinear enlargement"]
    B --> O["output(): mask, mix, channels not blurred"]
    UP --> O
```

The settings are computed once. A render without Quality samples each output pixel directly. A render with Quality runs the same per-pixel blur on the shrunk image, then enlarges it. Both paths end in the same masking and mixing step.

## Parameters

The stages below refer to these parameters by name. They are in panel order:

- **Type**: Zoom (the default), Radial or Linear.
- **R, G, B, A**: the channels that are blurred (R, G and B by default). The others keep the Source.
- **Holdout** (Zoom): None, R, G, B or A. The samples on pixels where this channel of the Source is not zero are left out.
- **Center** (Zoom, Radial; Linear with Use Target): the centre of the blur, default (320, 240).
- **Length**: 5 by default; pixels for Linear and Zoom, degrees for Radial. A negative value reverses Zoom (away from the centre) and Radial (clockwise). For Linear, its size is the length and its sign does not change the blur.
- **Angle** (Linear): the direction, in degrees: 0 is up, 90 is right; 45 by default.
- **Target** and **Use Target** (Linear): the direction goes from Center to Target instead of Angle; Target defaults to (480, 240).
- **Samples**: samples per pixel of Length (per degree for Radial), at least 1; 1 by default.
- **Pixel Aspect**: the blur is done as if the pixels were this many times wider than high, 1 by default. Negative values mirror the blur horizontally.
- **Quality**: its whole part $q \ge 1$ divides the image size, 1 by default (the best).
- **Pixel Offset** (Zoom): the whole part of this value; 0 by default.
- **Mix**, **Mask**, **Invert Mask**: the usual masking and mixing of the result with the Source.

Throughout, $x, y$ are pixel indices of the image being rendered. Pixel $x$ covers $[x, x+1)$ and is sampled at its index, $x$, which stands for its centre $x + 0.5$. $L$ is the length in those pixels, $s$ is Samples, $a$ is Pixel Aspect, and $q$ is the Quality divisor.

## The shared settings

The parameters are in canonical coordinates, but the blur works on pixels of the rendered image. So the first stage, [`blurSettings`](DirBlur2.cpp#L1392-L1415), converts everything once per render, before any pixel is touched. It calls one function per part, so that each conversion can be read on its own.

[`sampleSettings`](DirBlur2.cpp#L1421-L1437) computes the length in pixels, $L = |\text{Length}| \cdot r / q$, where $r$ is the horizontal render scale. Lengths are horizontal pixels of the full image, which is why only the horizontal render scale is used. It also fixes the number of samples ([`sampleCount`](DirBlur2.cpp#L239-L246)). Linear takes $n = \lceil L s \rceil$ samples, the samples closer than the length. Zoom takes $n = \lfloor L s \rfloor$ samples, the whole steps in the length. Both counts are clamped to $[1, 32768]$, and the first sample is always the pixel itself. Above 32768 samples, the samples are spread evenly over the whole length instead of being $1/s$ apart. This bounds the render time.

The geometry then depends on the type. [`linearGeometry`](DirBlur2.cpp#L1443-L1455) turns the direction into a step per sample. [`centreGeometry`](DirBlur2.cpp#L1461-L1474) places the centre of Zoom and Radial in the pixels of the (possibly shrunk) image. Let $(c_x, c_y)$ be the centre in pixels, measured from the bottom-left corner of pixel $(0, 0)$:

$$c_x = \frac{\text{Center}_x \cdot r}{\text{PAR}}, \qquad c_y = \text{Center}_y \cdot r .$$

The centre used by the samples is the index of the pixel whose centre it is, in the image $q$ times smaller:

$$z_x = \frac{c_x}{q} - \frac{1}{2}, \qquad z_y = \frac{c_y}{q} - \frac{1}{2} .$$

The division by $q$ is done on the position measured from the corner, not on the index. That is what keeps the blur in place at every Quality, and the Quality section comes back to it. Finally, [`zoomOptions`](DirBlur2.cpp#L1480-L1489) reads the direction of Zoom (outward for a negative Length), Pixel Offset ([`pixelOffsetSamples`](DirBlur2.cpp#L1189-L1199)) and Holdout. A Length of 0 is no blur at all, whatever Pixel Offset and Holdout are, which matches [`isIdentity`](DirBlur2.cpp#L1544-L1581).

All later stages work in these pixel units. The geometry sections that follow take $z_x, z_y$, $L$, $n$ and $s$ as given.

## Linear: samples along a direction

Linear is the simplest geometry, so it comes first. Its direction is a unit vector $(d_x, d_y)$, worked out by [`linearDirection`](DirBlur2.cpp#L1135-L1162). With Angle $\alpha$, it is $(\sin\alpha, \cos\alpha)$, so 0 is up and 90 is right. With Use Target, it is the vector from Center to Target, with $x$ divided by the pixel aspect ratio of the Source, then normalised. When Target is on Center there is no direction: each pixel is its only sample, and the plug-in is an identity.

Sample $k$ of the pixel $(x, y)$ is at

$$\left(x - \frac{k}{s}\,\frac{d_x}{a},\; y - \frac{k}{s}\, d_y\right), \qquad k = 0, \dots, n - 1,$$

so the samples go back against the direction. A Pixel Aspect $a$ divides the horizontal step, as if the pixels were $a$ times wider. Each position is rounded to the nearest pixel with [`nearestPixel`](DirBlur2.cpp#L224-L231), $\lfloor v + 0.5 \rfloor$, so halves go up. Then it is moved to the nearest pixel of the format, which makes Linear read the edge pixels outside the format. Outside the Source but inside the format, it reads black.

Linear is summed row by row in [`linearRow`](DirBlur2.cpp#L888-L924). Every pixel of a row has the same offsets, so the loop adds sample $k$ of every pixel, then sample $k + 1$. The figure below shows the samples of one pixel (red) with Length 8, Angle 60 and Samples 1. The shaded pixels are the ones the samples read.

![Linear samples](doc/linear.svg)

The eight samples step down and to the left, against the direction up-right, one pixel of length apart. Each one lands on the pixel nearest to it.

## Zoom: samples towards the centre

Zoom replaces the fixed direction of Linear with one direction per pixel: the ray from the pixel to the centre. [`zoomRay`](DirBlur2.cpp#L726-L759) computes that ray. The vector from the centre is $(v_x, v_y) = (x - z_x, y - z_y)$, and with Pixel Aspect its length is

$$\ell = \sqrt{(a\,v_x)^2 + v_y^2} .$$

The unit step towards the centre is $\left(\frac{a\,v_x}{\ell\,|a|}, \frac{v_y}{\ell}\right)$, reversed for a negative Length. A pixel closer to the centre than $L$ would overshoot it, so it takes only $\max(1, \lfloor \ell s \rfloor)$ samples, and no sample goes past the centre. The pixel at the centre ($\ell = 0$) has no direction, so it is its only sample ([`zoom`](DirBlur2.cpp#L803-L819)).

![Zoom samples](doc/zoom.svg)

In the figure, Length is 6 and Samples is 2, so there are twelve samples half a pixel apart, on the line from the red pixel to the green cross. The shaded pixels show that a sample reads the nearest pixel, so two samples often read the same pixel.

The walk along the ray, [`zoomWalk`](DirBlur2.cpp#L761-L801), also applies Pixel Offset and Holdout. Those two controls are described next, because they change which samples count.

## Pixel Offset and Holdout (Zoom)

The plain walk of the previous section takes samples $k = 0, \dots, n-1$, each $k/s$ pixels along the ray. Pixel Offset and Holdout change that list without changing its divisor, $n$.

A positive Pixel Offset $p$ (its whole part, at the render scale) makes the first $p$ samples black: they still count in the divisor, so the pixel darkens. A negative one adds $|p|$ samples before the pixel, at $k = -|p|, \dots, -1$. These are on the far side from the centre, or towards it with a negative Length, and they are not counted in the divisor, so the pixel can become brighter than the Source. At most 32768 are added; beyond that, the extra samples are cut, not spread. The pixel at the centre, which has no direction, is kept whatever Pixel Offset is.

Holdout names a channel. A sample that lands on a pixel where that channel of the Source is not zero is left out, and the walk goes on to replace it. The walk ends when it has $n$ samples, or when it is more than one pixel past the centre along the ray. Away from the centre, it ends when it is more than $L$ from the pixel. A guard of $2^{24}$ steps bounds the walk. With a holdout and a negative Pixel Offset, the added samples count towards the $n$ wanted and are never left out.

```mermaid
flowchart LR
    K["k = min(0, skip)"] --> B{"0 ≤ k < skip?"}
    B -- yes --> BLK["black sample, taken += 1"] --> N
    B -- no --> T["t = k / s"] --> F{"holdout and t > tMax?"}
    F -- yes --> E[stop]
    F -- no --> H{"held pixel?"}
    H -- yes --> N["k += 1"]
    H -- no --> A["add the sample, taken += 1"] --> N
    N --> C{"k < 0 or taken < wanted?"}
    C -- yes --> B
    C -- no --> E
```

The loop above is [`zoomWalk`](DirBlur2.cpp#L761-L801): `skip` is the Pixel Offset, `wanted` is $n$ (plus the added samples, with a holdout), and `tMax` is the distance limit along the ray.

## Radial: samples on an arc

Radial keeps Zoom's centre but moves the samples around it instead of towards it. [`radial`](DirBlur2.cpp#L839-L864) works in polar coordinates, with $x$ multiplied by Pixel Aspect. The pixel is at distance $\rho = \sqrt{(a\,v_x)^2 + v_y^2}$ from the centre. Its start angle is $\varphi_0 = \arctan\left(\frac{v_y}{a\,v_x}\right)$, given by [`radialStartAngle`](DirBlur2.cpp#L823-L837): it is $\pm\pi/2$ on the vertical line through the centre. Left of the centre the distance is taken negative instead of adding half a turn. Sample $k$ is at

$$\left(z_x + \frac{\rho_\pm \cos(\varphi_0 + k\,\delta)}{a},\; z_y + \rho_\pm \sin(\varphi_0 + k\,\delta)\right),$$

where $\rho_\pm$ is the signed distance and $\delta$ is the angle between two samples, negative for a clockwise blur.

Length is an angle $\theta$ here, in degrees, so it does not depend on the render scale. [`radialSamples`](DirBlur2.cpp#L268-L287) picks $\delta$. Near the centre the samples are $1/s$ degree apart, and there are $\lfloor \theta s \rfloor + 1$ of them. Far from the centre, one pixel of arc, $\arcsin(1/\rho)$, is less than a degree, so the samples are one pixel of arc apart divided by $s$, and there are as many as fit in $\theta$, rounded up. This keeps the samples about one pixel apart everywhere. The same cap of 32768 samples spreads them over the arc when there would be more.

![Radial samples](doc/radial.svg)

The red pixel is turned 40 degrees counter-clockwise around the green cross, one degree per sample. The samples follow the circle through the pixel, and the shaded pixels are the ones they read.

## Quality: the blur of a smaller image

The geometry sections assumed $q = 1$. Quality $q > 1$ reuses all of them on an image $q$ times smaller, so it can be explained only now. The steps are in [`processShrunk`](DirBlur2.cpp#L682-L713).

```mermaid
flowchart LR
    S["Source"] --> M["shrinkSource(), boxMeans():<br/>pixel i = mean of the box q i … q i + q - 1"]
    M --> B["the same blur, Length / q,<br/>centre at index c / q - 1/2"]
    B --> U["enlargeRow(), upTap():<br/>output x reads (x + 1/2) / q - 1/2, bilinear"]
    U --> O["output()"]
```

First, [`shrinkSource`](DirBlur2.cpp#L619-L640) and [`boxMeans`](DirBlur2.cpp#L642-L680) make each pixel $i$ of the small image the mean of the box of pixels $q i$ to $q i + q - 1$ of the Source. The pixels beyond the Source count as its edge pixels ([`boxAxis`](DirBlur2.cpp#L516-L539)). The small image covers the boxes that cover the Source, plus one box beyond each edge ([`shrinkRange`](DirBlur2.cpp#L309-L319)). Second, the blur of the earlier sections runs on that small image with the same settings. Length is already divided by $q$, and the centre sits at index $c/q - 1/2$. Third, [`enlargeRow`](DirBlur2.cpp#L1019-L1047) enlarges the result: output pixel $x$ reads the small image at $(x + 0.5)/q - 0.5$ ([`upTap`](DirBlur2.cpp#L999-L1017)), bilinearly, with the edges repeated. The window of the small image that a render window reads comes from [`enlargeReads`](DirBlur2.cpp#L325-L333) and [`shrinkWindows`](DirBlur2.cpp#L1830-L1898).

All three steps keep pixel centres aligned. Small pixel $i$ has its centre at $q i + q/2$ at full size. The centre index $c/q - 1/2$ is at full-size position $c$. The enlargement maps each output centre to the same point of the small image. So a lower Quality blurs more coarsely but in the same place.

![Quality 3](doc/quality.svg)

The figure shows Zoom at Quality 3. The boxes are the pixels of the small image, the samples are drawn at the centres of the boxes they read, and the cross is the centre, which stays where it is at full size.

DirBlur2Bare skips the shrink and the enlargement. It only divides Length (Linear, Zoom) and the centre (Zoom, Radial) by $q$, at full resolution, so its centre moves towards the origin. It is the inner step of DirBlur2, kept as a separate, obsolete plug-in: DirBlur2 is DirBlur2Bare plus the shrink and the enlargement. In the code the two share everything; the `_bare` flag of the plug-in only turns the shrink off.

```mermaid
flowchart TB
    subgraph DirBlur2
        A1[Source] --> A2["shrink q × q"] --> A3["blur: Length / q, centre / q"] --> A4["enlarge q ×"] --> A5[output]
    end
    subgraph DirBlur2Bare
        B1[Source] --> B3["blur: Length / q, centre / q, full size"] --> B5[output]
    end
```

## Regions of definition and of interest

Once the pixels are defined, the host still needs two answers: which pixels the plug-in writes, and which ones it reads. [`getRegionOfDefinition`](DirBlur2.cpp#L1784-L1827) answers the first. It grows the Source by the reach of the samples, one function per type ([`blurRod`](DirBlur2.cpp#L1671-L1694)):

- [`linearRod`](DirBlur2.cpp#L1699-L1717): by $\lfloor |L d_x| \rfloor + 1$ and $\lfloor |L d_y| \rfloor + 1$ on each side.
- [`zoomRod`](DirBlur2.cpp#L1724-L1756): by $\lfloor R \max(1, 1/|a|) \rfloor + 1$ horizontally and $\lfloor R \rfloor + 1$ vertically, where $R$ is $L$ or the reach of the samples a negative Pixel Offset adds, whichever is larger. The region always covers the centre with one pixel around it. A negative Length also takes at least the region the reference host gives that case.
- [`radialRod`](DirBlur2.cpp#L1761-L1778): to the box of the circle around the centre through the farthest corner of the Source, plus one pixel.

These bounds are the same on every side, and they are never smaller than what the samples can fill. At Quality above 1, the region is that of the small image's blur, enlarged.

[`getRegionsOfInterest`](DirBlur2.cpp#L1587-L1664) answers the second question. Linear and Zoom without a holdout read up to the reach of their samples around the render window; Linear also reads the nearest pixels of the format. Radial, and Zoom with a holdout, can read anywhere in the Source. With Quality, the plug-in reads the boxes behind the small pixels it uses.

## Output

The last stage, [`output`](DirBlur2.cpp#L981-L997), is common to every path. The blurred value is masked and mixed with the Source (Mix and the Mask clip). The channels that are not blurred take the Source value under the pixel.

## Edge cases

The geometry above has a few points where the formulas need care. Each case below says what the plug-in does and why:

- **Centre on a pixel.** The pixel at the centre has no direction, so for Zoom it is its only sample, and for Radial all of its samples are the centre. The pixels on the centre's row and column are treated like any other: their start angle is $0$ or $\pm\pi/2$ from [`radialStartAngle`](DirBlur2.cpp#L823-L837), with no special turn.
- **Ties.** A sample exactly half-way between two pixels reads the upper one ($\lfloor v + 0.5 \rfloor$). This rule stays the same when the image moves by whole pixels, which round-to-even would not.
- **Negative Length.** Zoom walks away from the centre for up to $L$, and Radial turns clockwise. Linear ignores the sign.
- **Pixel Aspect.** It is clamped to $[10^{-6}, 10^{6}]$ in size ([`pixelAspect`](DirBlur2.cpp#L1164-L1173)), keeping its sign. 0 and NaN give $10^{-6}$, the limit of a very narrow pixel, so the samples that move horizontally move very far. A negative value mirrors the blur horizontally.
- **Quality.** Only its whole part counts. Even and odd values both keep the centre in place, and a Length of 0 at Quality above 1 still shrinks and enlarges, so the result is the softened Source rather than an identity.
- **Very many samples.** Above 32768 samples per pixel the samples are spread over the length or arc. This keeps the render time bounded, at the cost of sparser samples.
- **Infinite Source.** The small image of Quality covers only the Source image the host gave, plus one box beyond each edge, so an infinite Source does not make an infinite image.

## Cost

Each output pixel costs one read per sample, so the render time is proportional to the number of output pixels times the number of samples: $n \approx L s$ for Linear and Zoom, and about $\theta \rho\, s / 57.3$ for Radial far from the centre. Linear is summed row by row, so its reads are sequential within a row. Zoom with a holdout may walk further than $n$ steps to replace held samples, up to $2^{24}$ steps. Quality $q$ divides the number of blurred pixels by $q^2$, and for Linear and Zoom also Length by $q$, so their blur costs about $q^3$ times less (Radial, whose Length is an angle, about $q^2$). The box means and the bilinear enlargement add a cost proportional to the image size.

## Known differences from the reference host

The reference host's directional blur node has the same parameters, and DirBlur2 matches its features: the parameters, their defaults and its visible behaviour. Where the two differ, the difference comes from a behaviour of the reference that DirBlur2 does not reproduce. The compatibility tests record each one as an expected failure, with a passing twin that bounds the difference as measured. The behaviours are:

- **Linear, channels that are not blurred.** The reference gives them the value of the format's left-edge pixel on the same row; DirBlur2 keeps the Source there. With Use Target and Target on Center, the reference outputs that left-edge pixel in every channel; DirBlur2 outputs the Source.
- **Pixel Aspect 0.** In the reference, a sample that moves horizontally reads column 0. DirBlur2 uses the limit of a very small Pixel Aspect.
- **Zoom, negative Pixel Offset.** The reference drops the added samples on rows farther from the centre than the pixel's own row, so the result depends on the orientation of the ray. DirBlur2 keeps every added sample.
- **Zoom, Holdout.** The reference stops the walk on a row, the first row one pixel or more past the centre, so a horizontal ray never stops before the edge of the image. DirBlur2 stops at the same distances, measured along the ray.
- **Zoom, near the centre.** In the reference, a pixel closer to the centre than one step is its only sample, and Pixel Offset and Holdout do not apply to it. DirBlur2 treats it like any other pixel.
- **Zoom, on the centre's row.** When the centre is between two pixels, the reference gives the pixel just left of the centre the value of the pixel nearest the centre. DirBlur2 does not.
- **Radial, on the centre's column.** The reference turns these pixels as if they were $\pi/2$ pixels right of the column, which makes a seam. DirBlur2 turns them from $\pm 90$ degrees.
- **Quality.** The reference divides a pixel-index centre by $q$, which moves its blur $(q-1)/2$ pixels up and to the right. Its inner step alone moves it by $(q-1)/(2q)$ pixels. With an even $q$, its enlargement also moves the result half a pixel to the right, and it resizes the channels that are not blurred along with the others. DirBlur2 keeps the blur centred and those channels unchanged.

With few samples, where to place a handful of point samples is a matter of taste rather than of feature. Those cases are judged against a converged render with many samples rather than pixel by pixel.
