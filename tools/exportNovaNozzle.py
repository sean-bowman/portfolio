'''
Export the NOVA worked-example nozzle for the portfolio Showcase.

Runs NOVA's shipped example configuration (src/NOVA/assets/NOVANozzle.json: 100 kN LOX/LH2
upper stage, expansion ratio 40, truncated ideal contour by method of characteristics, regen
jacket to the exit on a one-and-a-half-pass circuit) with figures off and export on, and
assembles the bodies of the run into one glTF binary with named nodes:

    walls     the jacket with the shroud round the outlet flare, the collar round the inlet
              manifold's ports, and the shells of the inlet manifold and the outlet volute
    coolant   the channels, the return bends and the manifold's ports, one of each, instanced
              round the axis, and the passages of the inlet manifold and the outlet volute
    lines     rings and meridians on the revolved walls, sections and lengthwise lines on the
              shells, for the viewer's lines mode

Every surface goes through NOVA's own STL writer. The volute files are the run's own. The swept
passages are NOVA's grids thinned to what a card needs, and the revolved walls are NOVA's outlines
turned by its own revolve, thinned the same way. The parts share NOVA's export frame, the axis on
-X with the chamber at +X, here in meters. The run's sizing numbers are written beside the model
for the Showcase card.

The geometry is NOVA's output and this script computes nothing physical. The numbers it
records carry the validation status of the NOVA worked example (NOVA docs/validationStatus.md).

Usage (from githubPagesSite/, with NOVA checked out beside it and Node on the path):
    python tools/exportNovaNozzle.py            solve the worked example (about three minutes)
    python tools/exportNovaNozzle.py --pickled  reuse the nozzle the last solve pickled
The script compresses the model for the web with gltf-transform (meshopt) and writes
public/assets/models/novaNozzle.glb and src/data/novaNozzleFacts.json.

Author: Sean Bowman
Date:   10/07/2026
'''

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy import sparse

from novaCase import loadPickledRun, readOption, runName, runWorkedExample, siteRoot, workDir

factsPath = siteRoot / 'src' / 'data' / 'novaNozzleFacts.json'
revolveSegments = 96
sectionStride = 3              # keep every third point of NOVA's closed 40-point channel section
wallTolerance = 1e-4           # [m] how far a dropped station of a revolved wall may lie off the chord
passageTolerance = 1e-4        # [m] the same for a passage's centerline and radius
creaseAngle = np.radians(35)   # faces that meet at more than this are shaded apart; the viewer inks the same edges
jacketRings = 16               # rings drawn on the jacket, evenly spaced along its wall
millimeters = 1e-3             # [m] the unit of NOVA's geometry files

def keptStations(points: np.ndarray, tolerance: float, always: list = ()) -> list:
    '''
    Stations of a curve that carry its shape (Douglas-Peucker), in any number of dimensions.

    Parameters:
    -----------
    points : np.ndarray
        The curve, shape (stations, dimensions) [m]
    tolerance : float
        Largest distance a dropped station may lie from the kept chord [m]
    always : list of int
        Stations kept whatever their distance

    Returns:
    --------
    list of int
    '''
    kept = sorted({0, len(points) - 1, *always})
    stack = list(zip(kept[:-1], kept[1:]))
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue
        chord = points[last] - points[first]
        offsets = points[first + 1:last] - points[first]
        length = np.dot(chord, chord)
        along = np.clip(offsets @ chord / length, 0.0, 1.0) if length > 0 else np.zeros(len(offsets))
        distance = np.linalg.norm(offsets - along[:, None] * chord, axis=1)
        worst = int(np.argmax(distance))
        if distance[worst] > tolerance:
            split = first + 1 + worst
            kept.append(split)
            stack.extend([(first, split), (split, last)])
    return sorted(kept)

def ringStations(curve: np.ndarray, count: int) -> list:
    '''
    Station indices spaced evenly in arc length along a curve, ends included.

    Parameters:
    -----------
    curve : np.ndarray
        Points along the curve, shape (stations, dimensions) [m]
    count : int
        Number of stations

    Returns:
    --------
    list of int
    '''
    arcLength = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
    targets = np.linspace(0.0, arcLength[-1], count)
    return sorted({int(np.argmin(np.abs(arcLength - target))) for target in targets})

def thinnedPassage(grid: tuple) -> tuple:
    '''
    A swept passage with fewer points: every third round the section, which makes a 13-sided tube,
    and the stations along it that carry its centerline and radius. Sixty channels at NOVA's full
    resolution are 590k triangles, more than a phone should draw for passages a few pixels wide.

    Parameters:
    -----------
    grid : tuple of np.ndarray
        x, y, z in NOVA's frame, shape (points round the section, stations) [m]

    Returns:
    --------
    tuple of np.ndarray
    '''
    points = np.stack([np.asarray(values) for values in grid], axis=-1)
    center = points[:-1].mean(axis=0)
    radius = np.linalg.norm(points[:-1] - center, axis=-1).mean(axis=0)
    stations = keptStations(np.column_stack([center, radius]), passageTolerance)
    rows = range(0, points.shape[0], sectionStride)
    return tuple(np.moveaxis(points[np.ix_(rows, stations)], -1, 0))

def jacketPieces(nozzle) -> list:
    '''
    The meridional outline of the jacket and its shrouds, as the pieces between its corners in
    NOVA's frame [m].

    A shroud starts on the jacket's own end face, so neither outline draws that face: it lies
    inside the metal.

    Returns:
    --------
    list of np.ndarray
        Pieces shaped (stations, 2), the hot wall first
    '''
    from NOVA.exports import jacketOutline
    # jacketOutline answers in the export frame, where the axial direction is negative
    jacket = [np.column_stack([-np.asarray(axial), radial]) for axial, radial in jacketOutline(
        nozzle.xRegenNozzleTrimmed, nozzle.rRegenNozzleTrimmed, nozzle.xNozzleShell, nozzle.rNozzleShell)]
    hotWall, aftFace, shell, forwardFace = jacket
    pieces = [hotWall, shell]
    for outline, face in ((nozzle.outletShroudOutline, forwardFace), (nozzle.inletShroudOutline, aftFace)):
        pieces += [face] if outline is None else [np.column_stack(piece) for piece in outline[:-1]]
    return pieces

def revolved(piece: np.ndarray) -> tuple:
    '''
    One piece of a meridional outline turned about the axis by NOVA's own revolve.

    Parameters:
    -----------
    piece : np.ndarray
        Axial position and radius, shape (stations, 2) [m]

    Returns:
    --------
    tuple of np.ndarray
        x, y, z grids in NOVA's frame, shape (stations, revolveSegments + 1) [m]
    '''
    from NOVA.nozzleVolutes import outlineSurface
    # outlineSurface closes the outline it is given with a last row back at the start
    return tuple(values[:-1] for values in outlineSurface([piece.T, piece[-1:].T.repeat(2, axis=1)], revolveSegments + 1))

def gridLines(grid: tuple, rows: list, columns: list) -> np.ndarray:
    '''
    Line segments along chosen rows and columns of a surface grid: the isoparametric curves
    a CAD tool draws on a surface. On a surface of revolution the rows are rings and the
    columns are meridians.

    Parameters:
    -----------
    grid : tuple of np.ndarray
        x, y, z in NOVA's frame, shape (m, n) [m]
    rows : list of int
        Row indices to draw along
    columns : list of int
        Column indices to draw along

    Returns:
    --------
    np.ndarray
        Segments in the export frame, shape (k, 2, 3) [m]
    '''
    from NOVA.exports import exportFrame
    points = np.stack(exportFrame(*grid, scale=1.0), axis=-1)
    lines = [points[row] for row in rows] + [points[:, column] for column in columns]
    return np.concatenate([np.stack([line[:-1], line[1:]], axis=1) for line in lines])

def creased(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    '''
    The mesh with its shading normals, split where faces meet at more than the crease angle.

    Each corner of a face takes the area-weighted mean normal of the faces round its vertex that
    lie within the crease angle of its own face, so a rim stays sharp and a bell stays smooth.
    '''
    corners = mesh.faces.reshape(-1)
    faceOf = np.repeat(np.arange(len(mesh.faces)), 3)
    touches = sparse.csr_matrix((np.ones(len(corners)), (np.arange(len(corners)), corners)))
    pairs = (touches @ touches.T).tocoo()
    normals = mesh.face_normals
    smooth = np.einsum('ij,ij->i', normals[faceOf[pairs.row]], normals[faceOf[pairs.col]]) > np.cos(creaseAngle)
    row, face = pairs.row[smooth], faceOf[pairs.col[smooth]]
    cornerNormals = np.zeros((len(corners), 3))
    np.add.at(cornerNormals, row, normals[face] * mesh.area_faces[face, None])
    cornerNormals /= np.linalg.norm(cornerNormals, axis=1)[:, None]
    # Corners that share a vertex and a normal share one vertex of the file
    _, first, index = np.unique(np.column_stack([corners, np.round(cornerNormals, 3)]), axis=0,
                                return_index=True, return_inverse=True)
    return trimesh.Trimesh(mesh.vertices[corners[first]], index.reshape(-1, 3),
                           vertex_normals=cornerNormals[first], process=False)

def readSurfaces(paths: list) -> trimesh.Trimesh:
    '''
    One part read back from the STL files NOVA wrote, in meters and ready to shade.
    '''
    mesh = trimesh.util.concatenate([trimesh.load_mesh(str(path)) for path in paths])
    mesh.apply_scale(millimeters)
    mesh.merge_vertices()
    # A grid that closes to a point, or runs along an edge, leaves facets with no area
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.remove_unreferenced_vertices()
    return creased(mesh)

def main() -> None:
    # Same case as the README worked example; only the outputs change (see novaCase.py)
    nozzle, config = loadPickledRun() if '--pickled' in sys.argv else runWorkedExample()
    from NOVA import __version__ as novaVersion
    from NOVA.exports import writeStl

    workDir.mkdir(parents=True, exist_ok=True)
    runDir = Path(nozzle.dataFolder)
    circuit = nozzle.coolantCircuitSolution

    def written(name: str, grids: list) -> list:
        '''Surface grids [m] written by NOVA's STL writer, one file each.'''
        paths = [workDir / f'{name}{index}.stl' for index in range(len(grids))]
        for path, grid in zip(paths, grids):
            writeStl(str(path), *grid)
        return paths

    # The jacket's wall keeps the stations its rings are drawn at, so the lines lie on the surface
    jacketGrids, jacketLines = [], []
    meridians = list(range(0, revolveSegments, revolveSegments // 24))
    for index, piece in enumerate(jacketPieces(nozzle)):
        # The hot wall and the shell carry rings along their length, the short pieces at their ends
        rings = ringStations(piece, jacketRings if index < 2 else 2)
        stations = keptStations(piece, wallTolerance, rings)
        grid = revolved(piece[stations])
        jacketGrids.append(grid)
        jacketLines.append(gridLines(grid, [stations.index(ring) for ring in rings], meridians))
    collarGrids = [revolved(np.column_stack(piece)) for piece in nozzle.inletCollarOutline]

    parts = {
        'jacket': written('jacket', jacketGrids),
        'inletCollar': written('inletCollar', collarGrids),
        'inletVoluteShell': [runDir / f'{runName}InletVoluteShell.stl'],
        'outletVoluteShell': [runDir / f'{runName}OutletVoluteShell.stl'],
        'inletVolute': [runDir / f'{runName}InletVolute.stl'],
        'outletVolute': [runDir / f'{runName}OutletVolute.stl'],
    }
    passages = {'channel': 'Channel', 'channelDown': 'ChannelDown', 'returnBend': 'ReturnBend', 'inletPort': 'InletPort'}
    for name, body in passages.items():
        parts[name] = written(name, [thinnedPassage(tuple(getattr(nozzle, f'{axis}{body}') for axis in 'xyz'))])

    lineSets = {'jacketLines': np.concatenate(jacketLines)}
    for side in ('Inlet', 'Outlet'):
        shell = tuple(np.asarray(getattr(nozzle, f'{axis}{side}VoluteShell')) for axis in 'xyz')
        rowCount, columnCount = shell[0].shape
        lineSets[f'{side.lower()}VoluteShellLines'] = gridLines(
            shell, list(range(0, rowCount, 4)), list(range(0, columnCount, columnCount // 4)))

    scene = trimesh.Scene()
    for name, paths in parts.items():
        mesh = readSurfaces(paths)
        scene.add_geometry(mesh, node_name=name, geom_name=name)
        print(f'{name:24s} {len(mesh.faces):8d} faces')
    for name, segments in lineSets.items():
        scene.add_geometry(trimesh.load_path(segments), node_name=name, geom_name=name)
        print(f'{name:24s} {len(segments):8d} segments')

    # NOVA builds one of each passage for the CAD tool to pattern. The rest of the jacket is the
    # same mesh rotated about the axis at the channel pitch: extra nodes that reference the
    # one mesh, which the compression step turns into GPU instances.
    downCount = int(circuit.down.channelCount)
    for name, count in (('channel', int(nozzle.nChannel)), ('channelDown', downCount), ('returnBend', downCount), ('inletPort', downCount)):
        for index in range(1, count):
            rotation = trimesh.transformations.rotation_matrix(index * 2.0 * np.pi / count, [1, 0, 0])
            scene.graph.update(frame_to=f'{name}{index}', frame_from=scene.graph.base_frame, matrix=rotation, geometry=name)

    rawGlbPath = workDir / 'novaNozzle.glb'
    scene.export(str(rawGlbPath), include_normals=True)

    # Meshopt compression and GPU instancing for the web. Parts stay separate meshes
    # (--join false) so the viewer can give each its own material.
    modelPath = siteRoot / 'public' / 'assets' / 'models' / 'novaNozzle.glb'
    subprocess.run(
        f'npx -y @gltf-transform/cli@4 optimize "{rawGlbPath}" "{modelPath}" '
        '--compress meshopt --instance true --join false --simplify false',
        shell=True, check=True, cwd=siteRoot
    )

    # Card numbers: the operating point straight from the configuration, sizes from the
    # generated geometry
    extents = scene.bounding_box.extents
    throatRadius = float(nozzle.nozzleScalingFactor)  # [m] from the choked throat area
    assert abs(np.min(nozzle.rNozzleWall) / throatRadius - 1) < 1e-3, 'the drawn throat is not the sized one'
    facts = {
        'novaVersion': novaVersion,
        'thrustKn': round(readOption(config, 'thrust') / 1e3),
        'propellants': f"{readOption(config, 'Oxidizer')}/{readOption(config, 'Fuel')}",
        'chamberPressureMpa': round(readOption(config, 'chamberPressure') / 1e6, 2),
        'mixtureRatio': readOption(config, 'OFRatio'),
        'expansionRatio': readOption(config, 'expansionRatio'),
        'lengthFraction': readOption(config, 'lengthFraction'),
        'inletAreaRatio': readOption(config, 'coolantInletAreaRatio'),
        'channelCount': int(nozzle.nChannel),
        'downChannelCount': downCount,
        'channelType': str(nozzle.channelType),
        'coolant': readOption(config, 'coolant'),
        'returnBendRadiusMm': round(float(circuit.turnaround.bendRadius) * 1e3, 1),
        # Hydraulic diameter of each scroll where it is widest
        'inletManifoldBoreMm': round(float(np.max(nozzle.inletVolute.hydraulicDiameter)) * 1e3),
        'outletVoluteBoreMm': round(float(np.max(nozzle.outletVolute.hydraulicDiameter)) * 1e3),
        'throatRadiusMm': round(throatRadius * 1e3, 1),
        'exitRadiusMm': round(float(nozzle.rNozzleWall[-1]) * 1e3, 1),
        'overallLengthMm': round(float(extents[0]) * 1e3),
        'overallDiameterMm': round(float(max(extents[1], extents[2])) * 1e3),
    }
    factsPath.write_text(json.dumps(facts, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(f'wrote {modelPath.name} ({os.path.getsize(modelPath) / 1e3:.0f} kB) and {factsPath.name}')
    print(json.dumps(facts, indent=2))

if __name__ == '__main__':
    main()
