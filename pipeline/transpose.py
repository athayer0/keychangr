import tempfile
from music21 import converter, key, interval, note as m21note, pitch as m21pitch


def transpose_score(musicxml_path: str, target_key: str) -> str:
    score = converter.parse(musicxml_path)

    # Read the key signature directly — statistical analysis misidentifies
    # C major as A minor because they share a key signature.
    key_sigs = list(score.recurse().getElementsByClass(key.KeySignature))
    if key_sigs:
        original_key = key_sigs[0].asKey("major")
    else:
        original_key = score.analyze("key")

    parts = target_key.strip().split()
    tonic = parts[0]
    mode = parts[1].lower() if len(parts) == 2 else "major"

    target = key.Key(tonic, mode)

    # Compute shortest-path semitone distance
    orig_ps = m21pitch.Pitch(original_key.tonic.name + "4").ps
    targ_ps = m21pitch.Pitch(target.tonic.name + "4").ps
    half_steps = int(targ_ps - orig_ps)
    if half_steps > 6:
        half_steps -= 12
    elif half_steps < -6:
        half_steps += 12

    # Build the interval from note objects so music21 computes the correct
    # diatonic quality and enharmonic spelling (e.g. D# not Eb in E major).
    orig_note = m21note.Note(original_key.tonic.name + "4")
    if half_steps >= 0:
        targ_note = m21note.Note(target.tonic.name + "4")
    else:
        targ_note = m21note.Note(target.tonic.name + "3")

    trans_interval = interval.Interval(orig_note, targ_note)
    transposed = score.transpose(trans_interval)

    tmp = tempfile.NamedTemporaryFile(suffix=".xml", delete=False)
    tmp.close()
    transposed.write("musicxml", fp=tmp.name)
    return tmp.name
