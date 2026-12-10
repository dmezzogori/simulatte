// The colours of the map (spec section 5.4, goal 7). Every colour the map draws comes from here.

/** A pallet, wherever it is drawn: the mark on a loaded vehicle and the fill of a holder. No other element uses it. */
const PALLET = 0x92400e;

export const PALETTE = {
  /** The canvas and the map's grid: the scene's colours before the map (the path without a map keeps its literals). */
  background: 0xf4f5f0,
  grid: 0xe7eae3,
  /** A lane of the floor. */
  strip: 0xcbd5e1,
  /** The direction marks on a lane. */
  chevron: 0x64748b,
  /** A node of the network at true-size level: fill, outline and id. */
  node: 0xffffff,
  nodeOutline: 0x64748b,
  nodeText: 0x475569,
  /** The outline of the selected element. */
  selected: 0x315b4b,
  /** A port of a placed entity. */
  port: 0x52695c,
  /** The scale bar and its length. */
  scaleBar: 0x0f172a,
  /** Labels of glyphs. */
  text: 0x303d36,
  /** The decorative trails of jobs moving between equipment. */
  trail: 0x668471,
  /** Vehicle states (spec section 5.4). */
  moving: 0x2563eb,
  waiting: 0xd97706,
  idle: 0x94a3b8,
  charging: 0x16a34a,
  stranded: 0xdc2626,
  /** A pallet (design §7); `load` is its older name, the same colour. */
  pallet: PALLET,
  load: PALLET,
  /** The short label of a vehicle, darker shades of its state colour so that text stays legible. */
  movingText: 0x1d4ed8,
  waitingText: 0xb45309,
  idleText: 0x475569,
  chargingText: 0x15803d,
  strandedText: 0xb91c1c,
  /** Fleet stripes, in fleet id order: yellow, magenta, navy, black, light cyan, pink; each contrasts with every state colour. */
  fleets: [0xfacc15, 0xc026d3, 0x1e1b4b, 0x0a0a0a, 0x67e8f9, 0xf9a8d4],
  /** Held floor and wait lines (spec section 5.5), translucent over the floor: plain, and held by the selection. */
  held: 0x2563eb,
  heldAlpha: 0.3,
  heldSelectedAlpha: 0.6,
  waitLine: 0xd97706,
  /** The selected vehicle's route ahead: the moving blue in a light casing. */
  route: 0x2563eb,
  /** The origin-to-destination arrow of a vehicle's mission (M12). */
  flow: 0x1e293b,
  /** Facilities (spec section 5.4; design §7): a buffer's body, and its outline, bay square and bay line. */
  buffer: 0xfef3c7,
  bufferOutline: 0xb45309,
  parking: 0x15803d,
  chargingStation: 0xdcfce7,
  chargingOutline: 0x15803d,
  /** A stand's outline (its body is the colour of a bay), and a production line's body, outline and marks (design §7). */
  stand: 0x475569,
  line: 0xe2e8f0,
  lineOutline: 0x475569,
  lineProducing: 0x2563eb,
  lineAwaiting: 0xd97706,
  /** The inside of a parking area at true-size level, and of a buffer's bay square. */
  bay: 0xffffff,
  /** The light outline every sprite carries, and the marks on a vehicle's body. */
  outline: 0xffffff,
  /** A rack's bands and the frame and cross bars of its cells. */
  rackBand: 0xe3e8ee,
  rackFrame: 0x64748b,
  /** A staging area's dotted outline and its cells. */
  stagingOutline: 0x475569,
  stagingCell: 0x94a3b8,
  /**
   * A dock's bracket (an empty dock is its bracket alone), and a truck: at a dock, a light violet trailer with a dark
   * violet outline and a dark violet cab at its front, the dock's closed end; its load is a pallet colour and its
   * windscreen the light outline's colour. The yard's mark is a truck in the dark violet outline alone (amber when a
   * truck in the yard is past its order's appointment, `waiting`). Violet is no state or facility colour; the nearest colours are two fleet
   * stripes (magenta and navy), drawn only as narrow stripes across vehicles.
   */
  dockBracket: 0x475569,
  truck: 0xddd6fe,
  truckOutline: 0x5b21b6,
  truckCab: 0x5b21b6,
} as const;
