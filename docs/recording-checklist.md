# Recording checklist for sign validation

Every take analysed by the standard pipeline (`backend/tools/validate_signs.py`) should follow this. The pre-flight checks catch the items marked **(checked)**. The rest decide how many angles can be measured and how tight the result is.

## Folder

- [ ] One folder per sign: `signs/<SignName>/front.mp4`, `side.mp4`, `suit.fbx`.
- [ ] All three files come from the **same performance** (one take), not separate repetitions.

## Suit (Rokoko Studio)

- [ ] Calibrate the suit and gloves right before the take, away from metal and magnets.
- [ ] Export FBX: Skeleton = **Mixamo**, **60 fps** **(checked)**, Characters = 0, clip start as time zero on, reference pose off, root motion off, constant key reducer off.

## Phones

- [ ] **Front phone** facing the signer, whole upper body and both hands in frame.
- [ ] **Side phone** 70–90° to one side (the signing-hand side), whole upper body in frame.
- [ ] Both at **60 fps** **(checked: warning below 50 fps)**, 1080p, stabilisation **off**, fast shutter (bright light).
- [ ] Phones on tripods; do not move them during the take.
- [ ] Plain background; clothing that contrasts with the background and the suit.

## The take

1. Start both phones, then the suit recording.
2. **Still hold 1–2 s** in the rest pose before signing **(checked: at least 0.4 s in the FBX)**. The pre-registered offset rule measures each angle's offset here.
3. Perform the sign once at natural speed.
4. **Still hold 1–2 s** after the sign.
5. Stop the recordings. The pipeline synchronises the videos and the FBX itself.

## What reduces the result

- A joint hidden from one phone (e.g. the far hip or arm behind the body in the side view) makes the angles that use it **NOT MEASURABLE**. Testing stops at that angle in the pre-registered order.
- No still hold before the sign → the sign is not analysed (pre-flight failure).
- 30 fps or motion blur → noisier keypoints and wider intervals.
