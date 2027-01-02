// Use only the package installed for this local harness.
import {createRequire} from "node:module";
export const {PGlite} = createRequire(import.meta.url)("@electric-sql/pglite");
