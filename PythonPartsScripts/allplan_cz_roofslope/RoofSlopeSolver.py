""" Planar slope solver for flat roofs with square drains.

The surface is the minimum of planes with a constant slope. The fall lines are limited to the
directions perpendicular to the drain edges (L-infinity metric in the drain frame). The result
is a set of planar facets with straight valleys, hips and ridges.
"""

from __future__ import annotations

import heapq
from collections.abc import Callable

import numpy as np
import shapely
from shapely.errors import GEOSException
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import split, unary_union
from shapely.strtree import STRtree

Facet = tuple[float, float, float, Polygon]    # plane z = a*x + b*y + c and its region


def _polys(geom) -> list[Polygon]:
    """ get the polygons of a geometry """

    if geom.is_empty:
        return []

    return [p for p in getattr(geom, "geoms", [geom]) if p.geom_type == "Polygon" and p.area > 1e-9]


class RoofSlopeSolver:
    """ Planar slope solver with axis aligned rectangular drains (x/y axes are the fall directions)
    """

    def __init__(self,
                 roof     : Polygon,
                 obstacles: list[Polygon],
                 drains   : list[Polygon],
                 slope    : float,
                 drain_z  : float | list[float] = 0.0,
                 progress : Callable[[int], None] | None = None):
        """ solve the roof

        Args:
            roof:      roof outline
            obstacles: obstacle outlines
            drains:    axis aligned rectangular drains, not overlapping
            slope:     slope as ratio (0.02 = 2 %)
            drain_z:   height of the drains (one value or one per drain)
            progress:  optional progress callback (percent)
        """

        if not drains:
            raise ValueError("no drain")

        self.s   = slope
        self.hz  = list(drain_z) if isinstance(drain_z, (list, tuple)) else [float(drain_z)] * len(drains)
        self.h0  = min(self.hz)
        self.off = [(z - self.h0) / slope for z in self.hz]
        self.eps = 1e-7

        self.drains = [Polygon(d.envelope) for d in drains]

        for i, drain in enumerate(self.drains):
            if any(drain.intersects(other) for other in self.drains[i + 1:]):
                raise ValueError("drains overlap")

        self.drain  = unary_union(self.drains)
        self.domain = roof.difference(unary_union(obstacles)) if obstacles else roof
        self.free   = self.domain.buffer(self.eps)
        self.cdom   = self.domain.difference(self.drain)

        minx, miny, maxx, maxy = self.domain.bounds

        self.center = np.array([(minx + maxx) / 2, (miny + maxy) / 2])
        self.L     = 3 * np.hypot(maxx - minx, maxy - miny)
        self.fan   = np.pi / 2
        self.theta = 0.0

        self.nodes = self._nodes()
        self.D     = self._dijkstra()
        if progress is not None:
            progress(10)
        self.edges = [(np.array(r.coords[i]), np.array(r.coords[i + 1]))
                      for g in getattr(self.cdom, "geoms", [self.cdom])
                      for r in [g.exterior, *g.interiors] for i in range(len(r.coords) - 1)]

        self.planes: list[tuple[float, float, float, Polygon]] = []

        self._build_planes()
        if progress is not None:
            progress(20)

        self.cells = self._cells(progress)


    #---------- distance ----------------------------------------------------

    def _nodes(self) -> np.ndarray:
        """ graph nodes = vertices of the free domain """

        pts = []

        for geom in getattr(self.domain, "geoms", [self.domain]):
            for ring in [geom.exterior, *geom.interiors]:
                pts += [np.array(c) for c in list(ring.coords)[:-1]]

        return np.array(pts)


    @staticmethod
    def _norm(d) -> float:
        return float(np.max(np.abs(np.asarray(d, float))))


    def _visible(self, a, b) -> bool:
        return self.free.covers(LineString([a, b]))


    def _direct(self, p) -> float:
        """ distance to the nearest visible drain, inf if none is visible """

        pnt = Point(p)

        best = np.inf

        for drain, off in zip(self.drains, self.off):
            if drain.covers(pnt):
                best = min(best, off)

        if np.isfinite(best):
            return best

        for drain, off in zip(self.drains, self.off):
            minx, miny, maxx, maxy = drain.bounds

            q = np.array([min(max(p[0], minx), maxx), min(max(p[1], miny), maxy)])
            d = self._norm(np.asarray(p, float) - q) + off

            if d < best and self._visible(p, q):
                best = d

        return best


    def _dijkstra(self) -> np.ndarray:
        n    = len(self.nodes)
        dist = np.array([self._direct(v) for v in self.nodes])
        heap = [(d, i) for i, d in enumerate(dist) if np.isfinite(d)]
        done = set()

        heapq.heapify(heap)

        while heap:
            d, i = heapq.heappop(heap)

            if i in done:
                continue

            done.add(i)

            for j in range(n):
                if j in done:
                    continue

                w = self._norm(self.nodes[i] - self.nodes[j])

                if d + w < dist[j] - 1e-12 and self._visible(self.nodes[i], self.nodes[j]):
                    dist[j] = d + w

                    heapq.heappush(heap, (dist[j], j))

        return dist


    #---------- sources -----------------------------------------------------

    def _shadow_point(self, v) -> Polygon:
        out = []

        for a, b in self.edges:
            if self._norm(a - v) <= self.eps or self._norm(b - v) <= self.eps:
                continue

            da, db = a - v, b - v

            if abs(da[0] * db[1] - da[1] * db[0]) < 1e-12:
                continue

            a2 = a + self.L * da / np.linalg.norm(da)
            b2 = b + self.L * db / np.linalg.norm(db)

            out.append(Polygon([a, b, b2, a2]).buffer(0))

        return unary_union(out)


    def _shadow_dir(self, n, p) -> Polygon:
        t     = np.array([-n[1], n[0]])
        ahead = Polygon([p - self.L * t, p + self.L * t,
                         p + self.L * t + self.L * n, p - self.L * t + self.L * n])
        out   = []

        for a0, b0 in self.edges:
            seg = LineString([a0, b0]).intersection(ahead)

            if seg.is_empty or seg.geom_type != "LineString" or seg.length < 1e-9:
                continue

            a, b = np.array(seg.coords[0]), np.array(seg.coords[-1])
            e    = b - a

            if abs(e[0] * n[1] - e[1] * n[0]) < 1e-12:
                continue

            if self.drain.boundary.distance(Point((a + b) / 2)) < 1e-9:
                continue

            out.append(Polygon([a, b, b + self.L * n, a + self.L * n]).buffer(0))

        return unary_union(out)


    def _angles(self) -> np.ndarray:
        return np.sort(np.mod(self.theta + np.arange(0, 2 * np.pi, self.fan), 2 * np.pi))


    def _fan(self, v, h):
        ang    = self._angles()
        shadow = self._shadow_point(v)

        for i, t in enumerate(ang):
            t0 = ang[i - 1] - (2 * np.pi if i == 0 else 0)
            t1 = ang[(i + 1) % len(ang)] + (2 * np.pi if i == len(ang) - 1 else 0)

            lo, hi = (t0 + t) / 2, (t + t1) / 2
            arc    = np.linspace(lo, hi, max(2, int((hi - lo) / 0.1) + 2))
            pts    = [v] + [v + self.L * np.array([np.cos(u), np.sin(u)]) for u in arc]
            reg    = Polygon(pts).buffer(0).intersection(self.cdom).difference(shadow)

            if reg.is_empty or reg.area < 1e-9:
                continue

            a, b = self.s * np.array([np.cos(t), np.sin(t)])

            self.planes.append((a, b, h - a * v[0] - b * v[1], reg))


    def _build_planes(self):
        s, h0 = self.s, self.h0

        for drain, hd in zip(self.drains, self.hz):
            ring = list(drain.exterior.coords)

            for i in range(len(ring) - 1):
                p, q = np.array(ring[i]), np.array(ring[i + 1])
                t    = (q - p) / np.linalg.norm(q - p)
                n    = np.array([t[1], -t[0]])

                if drain.contains(Point((p + q) / 2 + 1e-6 * n)):
                    n = -n

                strip = Polygon([p, q, q + self.L * n, p + self.L * n])
                reg   = strip.intersection(self.cdom).difference(self._shadow_dir(n, p))

                if not reg.is_empty:
                    self.planes.append((s * n[0], s * n[1], float(hd - s * (n @ p)), reg))

            for corner in ring[:-1]:
                self._fan(np.array(corner), hd)

        for j, v in enumerate(self.nodes):
            if np.isfinite(self.D[j]):
                self._fan(v, h0 + s * self.D[j])


    #---------- facets ------------------------------------------------------

    def _halfplane(self, g, c) -> Polygon:
        """ {x: g.x + c < 0} """

        gn = np.linalg.norm(g)
        u  = g / gn
        # Center the finite clipping polygon on the roof, not on the global origin.
        offset = np.clip(-(g @ self.center + c) / gn, -self.L, self.L)
        p0 = self.center + offset * u
        t  = np.array([-u[1], u[0]])
        T  = self.L * 2

        return Polygon([p0 - T * t, p0 + T * t, p0 + T * t - T * u, p0 - T * t - T * u])


    @staticmethod
    def _diff(a, b):
        """ difference with a fallback on a snapped grid when GEOS reports a topology error """

        try:
            return a.difference(b)
        except GEOSException:
            for grid in (1e-9, 1e-7, 1e-5, 1e-3):
                try:
                    return shapely.set_precision(a, grid).difference(shapely.set_precision(b, grid))
                except GEOSException:
                    continue

            return a.buffer(0).difference(b.buffer(0))


    def _cells(self, progress: Callable[[int], None] | None) -> list[Facet]:
        groups: dict[tuple, list] = {}

        for a, b, c, r in self.planes:
            groups.setdefault((round(a, 7), round(b, 7), round(c, 7)), []).append(r)

        planes = [(k, unary_union(v)) for k, v in groups.items()]
        cells  = []

        for i, ((a, b, c), region) in enumerate(planes):
            cell = region

            for j, ((a2, b2, c2), region2) in enumerate(planes):
                if i == j or cell.is_empty or not cell.intersects(region2):
                    continue

                g = np.array([a2 - a, b2 - b])

                if np.linalg.norm(g) < 1e-12:
                    lower = region2 if c2 < c - 1e-9 else None
                else:
                    lower = region2.intersection(self._halfplane(g, c2 - c))

                if lower is not None and not lower.is_empty:
                    cell = self._diff(cell, lower)

            merged = cell.buffer(1e-5, join_style=2).buffer(-2e-5, join_style=2).buffer(1e-5, join_style=2)

            for poly in _polys(merged):
                for piece in self._cut_holes(poly, np.array([a, b])):
                    cells.append((a, b, c, piece.simplify(1e-6)))

            if progress is not None:
                progress(20 + 75 * (i + 1) // len(planes))

        for drain, hd in zip(self.drains, self.hz):
            cells.append((0.0, 0.0, hd, drain))

        return self._conform(cells)


    def _cut_holes(self, poly: Polygon, g) -> list[Polygon]:
        """ split a facet with a hole along the fall line """

        if not poly.interiors:
            return [poly]

        u    = g / np.linalg.norm(g) if np.linalg.norm(g) > 0 else np.array([1.0, 0.0])
        h    = Polygon(poly.interiors[0]).centroid
        cut  = LineString([(h.x - self.L * u[0], h.y - self.L * u[1]),
                           (h.x + self.L * u[0], h.y + self.L * u[1])])
        out  = []

        for part in split(poly, cut).geoms:
            out += self._cut_holes(part, g) if part.interiors else [part]

        return out


    @staticmethod
    def _conform(cells: list[Facet]) -> list[Facet]:
        """ insert the shared vertices into the edges of the neighbours """

        pts = {}

        for *_, poly in cells:
            for x, y in poly.exterior.coords:
                pts[(round(x, 5), round(y, 5))] = Point(x, y)

        points = list(pts.values())
        tree   = STRtree(points)
        out    = []

        for a, b, c, poly in cells:
            ring = list(poly.exterior.coords)
            new  = [ring[0]]

            for u, v in zip(ring, ring[1:]):
                seg = LineString([u, v])
                hit = [(seg.project(points[i]), points[i]) for i in tree.query(seg.buffer(1e-7))
                       if seg.distance(points[i]) < 1e-7]

                for t, q in sorted(hit, key=lambda z: z[0]):
                    if 1e-5 < t < seg.length - 1e-5 and (q.x, q.y) != new[-1]:
                        new.append((q.x, q.y))

                new.append(v)

            out.append((a, b, c, Polygon(new)))

        return out


    def faces(self) -> list[list[tuple[float, float, float]]]:
        """ facets as lists of 3D points (counter clockwise seen from above) """

        result = []

        for a, b, c, poly in self.cells:
            poly = Polygon(poly.exterior)

            if not poly.exterior.is_ccw:
                poly = Polygon(list(poly.exterior.coords)[::-1])

            result.append([(x, y, a * x + b * y + c) for x, y in list(poly.exterior.coords)[:-1]])

        return result


if __name__ == "__main__":
    import time

    roof  = Polygon([(0, 0), (20, 0), (20, 12), (0, 12)])
    obst  = [Polygon([(6, 3), (9, 3), (9, 9), (6, 9)]), Polygon([(13, 5), (15, 5), (15, 7), (13, 7)])]
    drain = [Polygon([(10.9, 5.9), (11.1, 5.9), (11.1, 6.1), (10.9, 6.1)]),
             Polygon([(2.9, 10.9), (3.1, 10.9), (3.1, 11.1), (2.9, 11.1)])]

    t0  = time.time()
    res = RoofSlopeSolver(roof, obst, drain, 0.02)

    print("facets:", len(res.cells), f"{time.time() - t0:.1f}s",
          "coverage:", sum(c[3].area for c in res.cells) / res.domain.area)
