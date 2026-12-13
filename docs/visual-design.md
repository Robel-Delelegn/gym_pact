# GymPact strength-club visual refresh

The dashboard combines a custom interactive dumbbell mesh with editorial fitness photography. The scene uses perspective-projected 3D geometry in Canvas 2D; it is not a Blender video. Drag or arrow keys rotate the dumbbell. The motion control pauses the idle animation. Reduced-motion preference disables autoplay and CSS transitions. Off-screen and hidden pages suspend animation. Routine data refreshes preserve the scene and its pause state. No third-party rendering runtime or network requests are needed for the scene.

## Artwork

Project asset: `public/assets/training-partners.jpg` (213 KB JPEG). Generated using the built-in image generation tool, then encoded to JPEG for delivery. This illustrative photograph is not a picture of GymPact members or a testimonial. The original existing gym-floor image is retained for the gym detail card.

Generation prompt:

> Use case: photorealistic-natural. Asset type: wide editorial fitness photograph for GymPact, a premium gym accountability website. Two adult training partners in a refined industrial strength gym, one seated preparing a dumbbell exercise, the other standing alongside supporting, candid moment of quiet focus before the lift. Authentic athletic bodies, natural charcoal workout clothing, no visible logos. Dramatic natural side light from tall windows, tactile black rubber floor, brushed steel equipment, warm daylight, rich deep shadows with clear subject visibility. Cinematic sports editorial photography, sophisticated restrained color, realistic anatomy and equipment, slight film grain, no artificial glow. Wide landscape composition with both people in right two thirds and dark architectural space on left for interface text added separately. No text, no graphics, no watermarks. Save the generated image for use in the local project.

## Validation

Browser checks: desktop and 390px phone layout; no horizontal overflow; image loaded; pause control changes state; keyboard rotation. Existing backend behavior is unchanged except the explicit public allowlist now serves the two new assets. HTTP tests include these routes and retain private-file exclusion checks.
