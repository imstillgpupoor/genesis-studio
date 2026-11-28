// Wire types shared with python/genesis_studio/server/app.py

export interface OptionRef {
  type: string;
  params: Record<string, unknown>;
}

export interface EntityNode {
  id: string;
  name: string;
  morph: OptionRef;
  material: OptionRef | null;
  surface: OptionRef | null;
}

export interface Stage {
  format_version: number;
  settings: Record<string, OptionRef>;
  entities: EntityNode[];
}

export interface History {
  canUndo: boolean;
  canRedo: boolean;
  undoLabel: string | null;
  redoLabel: string | null;
}

export interface RuntimeStatus {
  mode: "edit" | "playing" | "paused";
  generation: number;
  step: number;
  t: number;
  dt: number | null;
  building: boolean;
  lastBuildSeconds: number | null;
  lastError: string | null;
  backend: string;
}

export interface LinkMesh {
  mesh: number; // index into GeometryHeader.meshes
  color: [number, number, number] | null;
}

/** A unique mesh in the geometry blob: uint16 positions quantized inside [min, min + extent]. */
export interface MeshInfo {
  vCount: number;
  iCount: number;
  min: [number, number, number];
  extent: [number, number, number];
  positions: number; // byte offset
  indices: number; // byte offset
  indexType: 16 | 32;
}

export interface LinkInfo {
  idx: number;
  name: string;
  entity: string;
  nodeId: string | null;
  morph: string | null;
  isBase: boolean;
  meshes: LinkMesh[];
}

export interface GeometryHeader {
  type: "geometry";
  generation: number;
  nLinks: number;
  links: LinkInfo[];
  meshes: MeshInfo[];
  bytes: number;
  url: string;
}

// JSON Schema subset produced by pydantic
export interface JsonSchema {
  type?: string;
  anyOf?: JsonSchema[];
  enum?: unknown[];
  const?: unknown;
  prefixItems?: JsonSchema[];
  items?: JsonSchema;
  minItems?: number;
  maxItems?: number;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  exclusiveMaximum?: number;
  default?: unknown;
  title?: string;
  properties?: Record<string, JsonSchema>;
  $ref?: string;
}

export interface OptionDescription {
  type: string;
  summary: string;
  schema: (JsonSchema & { properties: Record<string, JsonSchema> }) | null;
  schemaError: string | null;
  fields: Record<string, { doc: string; pyType: string }>;
}

// Parameters the runtime changes without a rebuild (mirror of LIVE_PARAMS in core/commands.py).
export const LIVE_PARAMS = new Set(["morph.pos", "morph.quat", "morph.euler", "material.friction"]);
