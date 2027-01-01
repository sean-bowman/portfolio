/* ========================================
   SHOWCASE MODELS
   One entry per card on the Showcase page
   Sean Bowman [10/05/2026]
   ======================================== */

// @ts-check

// To add a model: put a GLB (preferred, meshopt-compressed) or STL file in
// public/assets/models/ and add an entry below. The shared renderer in
// src/scripts/showcase/ draws any number of cards. Personal or public geometry only:
// nothing derived from employer hardware.

import novaFacts from './novaNozzleFacts.json';
import boardFacts from './pySurfBoardFacts.json';

/**
 * NOVA's channelType values as card text
 * @type {Record<string, string>}
 */
const channelShapes = { circle: 'circular', rectangular: 'rectangular', helical: 'helical' };

/**
 * @typedef {Object} ModelSpec
 * @property {string} label
 * @property {string} value
 */

/**
 * @typedef {Object} ShowcaseModel
 * @property {string} name - Card title
 * @property {string} description - Card paragraph
 * @property {string} filePath - Model path relative to the base path (.glb or .stl)
 * @property {string} sourceUrl - Repository that generated the model
 * @property {string} sourceLabel - Link text for sourceUrl
 * @property {ModelSpec[]} specs - Rows of the card's spec list, units in the values
 * @property {string} [note] - Provenance or validation line under the specs
 * @property {string} [noteUrl] - Link for the note
 * @property {boolean} [wide] - Span the full grid width
 * @property {string[]} modes - Render modes offered, first is the default (solid, jacket, lines)
 * @property {Record<string, string>} [partRoles] - Material role ('wall' or 'coolant') per glTF node name; unlisted parts are walls
 * @property {string} [wallToken] - Site token the walls take their color from; --scene-structure by default
 * @property {[number, number, number]} [rotation] - Euler rotation [rad] that orients the model
 * @property {[number, number, number]} [viewDirection] - Home camera direction from the model center
 */

/** @type {ShowcaseModel[]} */
export const showcaseModels = [
    {
        name: 'Regeneratively Cooled Nozzle',
        description: `NOVA's worked example: a ${novaFacts.thrustKn} kN ${novaFacts.propellants} upper-stage nozzle. The method of characteristics sets the contour. The ${novaFacts.coolant.toLowerCase()} enters a ring manifold at an area ratio of ${novaFacts.inletAreaRatio}, runs down ${novaFacts.downChannelCount} channels to the exit, turns through a return bend into the channel beside, and runs back up to the outlet volute at the injector. It is warmed in the bell before it reaches the throat. A thermal solve sizes every channel against the wall limit; the shell, the ribs between channels and the manifolds are sized to the coolant's pressure. Pointed roofs and sloped skirts on the manifolds let the part print standing on its exit plane without supports. Every surface comes from NOVA's own STL writer.`,
        filePath: 'assets/models/novaNozzle.glb',
        sourceUrl: 'https://github.com/sean-bowman/NOVA',
        sourceLabel: 'sean-bowman/NOVA',
        specs: [
            { label: 'Thrust', value: `${novaFacts.thrustKn} kN` },
            { label: 'Propellants', value: `${novaFacts.propellants}, O/F ${novaFacts.mixtureRatio}` },
            { label: 'Chamber pressure', value: `${novaFacts.chamberPressureMpa} MPa` },
            { label: 'Contour', value: `Truncated ideal, ${Math.round(novaFacts.lengthFraction * 100)}% length` },
            { label: 'Area ratio', value: `${novaFacts.expansionRatio}` },
            { label: 'Throat / exit radius', value: `${novaFacts.throatRadiusMm} / ${novaFacts.exitRadiusMm} mm` },
            { label: 'Envelope', value: `${novaFacts.overallLengthMm} mm long, ${novaFacts.overallDiameterMm} mm diameter` },
            { label: 'Cooling', value: `One and a half passes to the exit, ${novaFacts.downChannelCount} down and ${novaFacts.channelCount} up ${channelShapes[novaFacts.channelType] ?? novaFacts.channelType} channels` },
            { label: 'Return bends', value: `${novaFacts.downChannelCount}, ${novaFacts.returnBendRadiusMm} mm bend radius` },
            { label: 'Manifold bores', value: `Up to ${novaFacts.inletManifoldBoreMm} mm inlet, ${novaFacts.outletVoluteBoreMm} mm outlet (hydraulic)` }
        ],
        note: "Throat sizing matches CEA's characteristic velocity to 0.02%. Thrust per unit mass flow is within 0.05% of an inviscid finite-volume solution, which is a cross-check between two codes; the flowfield is not validated point by point. The cooling circuit and the print check are not validated against hardware.",
        noteUrl: 'https://github.com/sean-bowman/NOVA/blob/main/docs/validationStatus.md',
        wide: true,
        modes: ['solid', 'jacket', 'lines'],
        partRoles: {
            channel: 'coolant',
            channelDown: 'coolant',
            returnBend: 'coolant',
            inletPort: 'coolant',
            inletVolute: 'coolant',
            outletVolute: 'coolant'
        },
        // NOVA's exports run the nozzle axis along -X (chamber at +X); this turns the exit to
        // the right
        rotation: [0, 0, Math.PI],
        viewDirection: [0.42, 0.32, 1]
    },
    {
        name: 'Parametric Surfboard',
        description: `pySurf's default thruster, built from the three views a shaper draws: the planform and the deck and bottom rockers are C1-continuous cubic Bezier sections, and each cross section's deck and bottom contours meet at the rail, flatter toward the stringer by exponents that change along the board. pySurf's own STL writer made the surface; the line drawing is its rails, both rockers and ${boardFacts.sectionCount} of its cross sections.`,
        filePath: 'assets/models/pySurfThruster.glb',
        sourceUrl: 'https://github.com/sean-bowman/pySurf',
        sourceLabel: 'sean-bowman/pySurf',
        specs: [
            { label: 'Dimensions', value: `${boardFacts.lengthFtIn} x ${boardFacts.widthIn} in x ${boardFacts.maxThicknessIn} in` },
            { label: 'Volume', value: `${boardFacts.volumeLiters.toFixed(1)} L (${boardFacts.volumeCubicInches.toLocaleString('en-US')} cubic in)` },
            { label: 'Nose / tail', value: `${boardFacts.noseShape === 'point' ? 'Pointed' : boardFacts.noseShape} / ${boardFacts.tailShape}` },
            { label: 'Bottom rocker', value: `${boardFacts.noseRockerIn} in nose, ${boardFacts.tailRockerIn} in tail` },
            { label: 'Surface', value: `${boardFacts.stations} stations, ${boardFacts.pointsPerContour} points per deck and bottom contour; drawn here at ${boardFacts.drawnStations} and ${boardFacts.drawnPointsPerContour}` }
        ],
        note: 'Not validated: the planform and rocker are matched by eye to photographs of a reference thruster, and the cross sections are calibrated to that board\'s own STL, within 0.9% of the local thickness (rms) over the middle of the board.',
        noteUrl: 'https://github.com/sean-bowman/pySurf#surfboard',
        wide: true,
        modes: ['solid', 'lines'],
        // A smooth part has few creases to ink, so it needs a body color that stands off the
        // view's ground in both themes: foam white, or pale sea green at night
        wallToken: 'scene-foam',
        // pySurf's frame has the thickness along z; this turns it to three.js's y-up
        rotation: [-Math.PI / 2, 0, 0],
        viewDirection: [0.5, 1.5, 0.7]
    }
];
