"""Country of registration from a 24-bit aircraft address.

ICAO hands each state a block of addresses (Annex 10, Volume III), so the
address alone says where an aircraft is registered. The table has the blocks
that turn up in practice; an address outside them has no answer.
"""

from __future__ import annotations

from bisect import bisect_right
from typing import NamedTuple


class Country(NamedTuple):
    name: str
    #: ISO 3166-1 alpha-2, lower case, which is how flag images are named.
    iso: str


_BLOCKS = """
008000-00ffff South Africa|za
010000-017fff Egypt|eg
018000-01ffff Libya|ly
020000-027fff Morocco|ma
028000-02ffff Tunisia|tn
038000-038fff Cote d'Ivoire|ci
040000-040fff Ethiopia|et
044000-044fff Ghana|gh
04c000-04cfff Kenya|ke
064000-064fff Nigeria|ng
06a000-06a3ff Qatar|qa
070000-070fff Senegal|sn
088000-088fff Togo|tg
096000-0963ff Cape Verde|cv
0a0000-0a7fff Algeria|dz
0a8000-0a8fff Bahamas|bs
0aa000-0aa3ff Barbados|bb
0ac000-0acfff Colombia|co
0ae000-0aefff Costa Rica|cr
0b0000-0b0fff Cuba|cu
0b2000-0b2fff El Salvador|sv
0b4000-0b4fff Guatemala|gt
0b6000-0b6fff Guyana|gy
0b8000-0b8fff Haiti|ht
0ba000-0bafff Honduras|hn
0be000-0befff Jamaica|jm
0c0000-0c0fff Nicaragua|ni
0c2000-0c2fff Panama|pa
0c4000-0c4fff Dominican Republic|do
0c6000-0c6fff Trinidad and Tobago|tt
0d0000-0d7fff Mexico|mx
0d8000-0dffff Venezuela|ve
100000-1fffff Russia|ru
300000-33ffff Italy|it
340000-37ffff Spain|es
380000-3bffff France|fr
3c0000-3fffff Germany|de
400000-43ffff United Kingdom|gb
440000-447fff Austria|at
448000-44ffff Belgium|be
450000-457fff Bulgaria|bg
458000-45ffff Denmark|dk
460000-467fff Finland|fi
468000-46ffff Greece|gr
470000-477fff Hungary|hu
478000-47ffff Norway|no
480000-487fff Netherlands|nl
488000-48ffff Poland|pl
490000-497fff Portugal|pt
498000-49ffff Czechia|cz
4a0000-4a7fff Romania|ro
4a8000-4affff Sweden|se
4b0000-4b7fff Switzerland|ch
4b8000-4bffff Turkey|tr
4c0000-4c7fff Serbia|rs
4c8000-4c83ff Cyprus|cy
4ca000-4cafff Ireland|ie
4cc000-4ccfff Iceland|is
4d0000-4d03ff Luxembourg|lu
4d2000-4d23ff Malta|mt
4d4000-4d43ff Monaco|mc
500000-5003ff San Marino|sm
501c00-501fff Croatia|hr
502c00-502fff Latvia|lv
503c00-503fff Lithuania|lt
505c00-505fff Slovakia|sk
506c00-506fff Slovenia|si
508000-50ffff Ukraine|ua
511000-5113ff Estonia|ee
514000-5143ff Georgia|ge
600800-600bff Azerbaijan|az
683000-6833ff Kazakhstan|kz
702000-702fff Bangladesh|bd
706000-706fff Kuwait|kw
70c000-70c3ff Oman|om
710000-717fff Saudi Arabia|sa
718000-71ffff South Korea|kr
728000-72ffff Iraq|iq
730000-737fff Iran|ir
738000-73ffff Israel|il
740000-747fff Jordan|jo
748000-74ffff Lebanon|lb
750000-757fff Malaysia|my
758000-75ffff Philippines|ph
760000-767fff Pakistan|pk
768000-76ffff Singapore|sg
770000-777fff Sri Lanka|lk
780000-7bffff China|cn
7c0000-7fffff Australia|au
800000-83ffff India|in
840000-87ffff Japan|jp
880000-887fff Thailand|th
888000-88ffff Vietnam|vn
894000-894fff Bahrain|bh
896000-896fff United Arab Emirates|ae
899000-8993ff Taiwan|tw
8a0000-8a7fff Indonesia|id
a00000-afffff United States|us
c00000-c3ffff Canada|ca
c80000-c87fff New Zealand|nz
c88000-c88fff Fiji|fj
e00000-e3ffff Argentina|ar
e40000-e7ffff Brazil|br
e80000-e80fff Chile|cl
e84000-e84fff Ecuador|ec
e88000-e88fff Paraguay|py
e8c000-e8cfff Peru|pe
e90000-e90fff Uruguay|uy
e94000-e94fff Bolivia|bo
"""


def _parse(text: str) -> list[tuple[int, int, Country]]:
    blocks = []
    for line in text.strip().splitlines():
        span, _, label = line.partition(" ")
        first, last = (int(part, 16) for part in span.split("-"))
        blocks.append((first, last, Country(*label.split("|"))))
    return blocks


BLOCKS = _parse(_BLOCKS)
_STARTS = [first for first, _, _ in BLOCKS]


def country_of(hex_code: str) -> Country | None:
    """Where the address is registered; None for an address outside the table
    and for a synthetic one (``~`` prefix), which belongs to nobody."""
    try:
        address = int(hex_code, 16)
    except ValueError:
        return None
    index = bisect_right(_STARTS, address) - 1
    if index >= 0 and address <= BLOCKS[index][1]:
        return BLOCKS[index][2]
    return None
