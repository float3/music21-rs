/**
 * Forte's set classes: what music21's `chord.tables` answers. The tables are
 * the engine's; this module has music21j's names and shapes for them.
 *
 * An address says which set class: an object, as `seekChordTablesAddress`
 * gives it, or `[cardinality, forteClass, inversion]`.
 */

import { raw } from './engine/index.js';

export interface ChordTablesAddress {
    /** How many pitch classes the set class has. */
    cardinality: number;
    /** Its number among those of that many: the `11` of `3-11`. */
    forteClass: number;
    /** `0` where it is its own inversion, else `1` or `-1`. */
    inversion?: number;
    /** The pitch class its normal form starts on. */
    pcOriginal?: number;
}

export type Address = ChordTablesAddress|number[];

/** An address's parts, as the engine takes them. */
function partsOf(address: Address): [number, number, number|undefined] {
    if (Array.isArray(address)) {
        return [address[0], address[1], address[2]];
    }
    return [address.cardinality, address.forteClass, address.inversion];
}

/** An address from the parts the engine gives. */
function addressOf(parts: ArrayLike<number>): ChordTablesAddress {
    return {
        cardinality: parts[0],
        forteClass: parts[1],
        inversion: parts[2],
        pcOriginal: parts[3],
    };
}

export function forteIndexToInversionsAvailable(card: number, index: number): number[] {
    return Array.from(raw.forte_inversions(card, index));
}

export function addressToTransposedNormalForm(address: Address): number[] {
    return Array.from(raw.forte_normal_form(...partsOf(address)));
}

export function addressToPrimeForm(address: Address): number[] {
    const [cardinality, forteClass] = partsOf(address);
    return Array.from(raw.forte_prime_form(cardinality, forteClass));
}

export function addressToIntervalVector(address: Address): number[] {
    return Array.from(raw.forte_interval_vector(...partsOf(address)));
}

/** Every set class with this interval vector: two where they are Z-related. */
export function intervalVectorToAddress(vector: number[]): ChordTablesAddress[] {
    const classes = raw.forte_classes_with_vector(Uint8Array.from(vector));
    const addresses: ChordTablesAddress[] = [];
    for (let i = 0; i < classes.length; i += 2) {
        addresses.push(addressOf([classes[i], classes[i + 1]]));
    }
    return addresses;
}

export function addressToZAddress(address: Address): ChordTablesAddress|undefined {
    const related = raw.forte_z_relation(...partsOf(address));
    return related.length === 0 ? undefined : addressOf(related);
}

/** What the set class is called; undefined where it has no common name. */
export function addressToCommonNames(address: Address): string[]|undefined {
    return raw.forte_common_names(...partsOf(address));
}

/** `3-11B`, or `3-11` where `classification` is `tni`. */
export function addressToForteName(address: Address, classification: string = 'tn'): string {
    const naming = classification.toLowerCase() === 'tn'
        ? raw.ForteNaming.Tn
        : raw.ForteNaming.TnI;
    return raw.forte_name(...partsOf(address), naming);
}

export function seekChordTablesAddress(
    c: { orderedPitchClasses: number[] },
): ChordTablesAddress {
    return addressOf(raw.chord_table_address(Uint8Array.from(c.orderedPitchClasses)));
}
