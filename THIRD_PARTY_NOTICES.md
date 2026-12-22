# Third-party notices

elevendash ships one third-party library and two typefaces, and copies them unchanged into every dashboard it writes.
The Windows app also bundles one more third-party library. The Windows app's folder holds this file and elevendash's
LICENSE.

## D3 7.8.5

`src/elevendash/web/d3.min.js`, from https://d3js.org. Licensed under the ISC License:

```
Copyright 2010-2023 Mike Bostock

Permission to use, copy, modify, and/or distribute this software for any purpose
with or without fee is hereby granted, provided that the above copyright notice
and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND
FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS
OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER
TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF
THIS SOFTWARE.
```

## pypdf 7.2.0

https://github.com/py-pdf/pypdf, which reads the text of a coaching book added as a PDF. The Windows app bundles it,
unchanged, with its licence file as pypdf ships it (`LICENSE-pypdf.txt` in the app's folder); from source it is
optional (`pip install elevendash[books]`). Licensed under the BSD 3-Clause License (the contributors' e-mail
addresses, in the original file, are left out here):

```
Copyright (c) 2006-2008, Mathieu Fenniak
Some contributions copyright (c) 2007, Ashish Kulkarni
Some contributions copyright (c) 2014, Steve Witham

All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

* Redistributions of source code must retain the above copyright notice,
this list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice,
this list of conditions and the following disclaimer in the documentation
and/or other materials provided with the distribution.
* The name of the author may not be used to endorse or promote products
derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```

## Barlow Condensed and Inter

The dashboards and the project site are set in two typefaces, each under the SIL Open Font License 1.1. The font files
are in `src/elevendash/web/fonts/` for the dashboards and in `pages/fonts/` for the project site, copied unchanged. The
full text of each licence is in both folders:

- Barlow Condensed (Bold, ExtraBold), Copyright 2017 The Barlow Project Authors, https://github.com/jpt/barlow:
  `OFL-BarlowCondensed.txt`
- Inter (Regular, SemiBold), Copyright 2016 The Inter Project Authors, https://github.com/rsms/inter:
  `OFL-Inter.txt`

A dashboard names both typefaces, their authors and the licence in a comment where it holds the fonts.

## Names

Eleven Table Tennis is a game by For Fun Labs; Meta Quest is a product of Meta; 11hero is an independent site. elevendash
is not affiliated with or endorsed by any of them, and uses their names only to say what it works with.
