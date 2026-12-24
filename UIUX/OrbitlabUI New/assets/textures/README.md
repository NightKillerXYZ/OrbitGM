# Optional planetary textures

At desktop launch, OrbitLab prepares local copies of available planetary
textures from the GMAT installation specified in GMAT_PATH (or bundled
under tools/gmat). The source repository does not distribute these JPEGs.
The viewer falls back to a plain shaded sphere if a texture is unavailable.
Mercury and Uranus have procedural rendering. The original GMAT distribution
README and CREDITS.md identify the image sources. Existing local textures
are not overwritten. No network download or cloud model is used.
