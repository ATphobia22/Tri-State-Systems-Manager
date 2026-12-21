# Twinmotion adapter

Twinmotion receives reviewed presentation assets through Datasmith, IFC or
glTF-compatible workflows supported by the installed Twinmotion release.
Export a TSM adapter package first. Import only assets whose hashes and receipt
have passed validation. Keep the original engineering coordinate reference,
vertical datum, epoch and units in the receipt; do not assume that a visual
scene origin is a geodetic transformation. Twinmotion output is presentation
evidence and cannot supersede survey, terrain or solver evidence.
