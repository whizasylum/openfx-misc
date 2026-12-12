/* ***** BEGIN LICENSE BLOCK *****
 * This file is part of openfx-misc <https://github.com/NatronGitHub/openfx-misc>,
 * (C) 2018-2021 The Natron Developers
 * (C) 2013-2018 INRIA
 *
 * openfx-misc is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 2 of the License, or
 * (at your option) any later version.
 *
 * openfx-misc is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with openfx-misc.  If not, see <http://www.gnu.org/licenses/gpl-2.0.html>
 * ***** END LICENSE BLOCK ***** */

/*
 * Roto's Premultiply of one source value, in a header so that the functional test
 * tests/formulas/functional/infinite_limits.cpp checks it without a host.
 */

#ifndef OFXMISC_ROTOPREMULT_H
#define OFXMISC_ROTOPREMULT_H

#include <cmath> // std::isinf

#include "ofxsMerging.h" // MergeImages2D::mergeDoubleToPIX

// The source value v times the shape alpha (maxValue is opaque). An infinite source or alpha is kept, and the
// product guards only its own NaN, inf * 0: a zero alpha gives 0, also for an infinite source, and a zero source
// stays 0 (its sign too) for an infinite alpha. A NaN alpha stays NaN, and so does a NaN source where the alpha
// is not 0. A product beyond the range of PIX is +-inf in float, and clamped to the range in an integer PIX.
template <class PIX, int maxValue>
inline PIX
rotoPremultiplied(PIX v,
                  PIX alpha)
{
    return (alpha == 0) ? PIX() :
           ( (v == 0) && std::isinf( (double)alpha ) ) ? v :
           OFX::MergeImages2D::mergeDoubleToPIX<PIX>(v * (alpha / (double)maxValue));
}

#endif // OFXMISC_ROTOPREMULT_H
