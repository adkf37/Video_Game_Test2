extends RefCounted
## Faceted peaks, a glacial lake and woven trail markers for the high passes.
static func build(track: Node3D) -> void:
	var ice := AlpineArt.material(Color("#fff6ed"))
	var stone := AlpineArt.material(Color("#754e50"))
	var colors := [Color("#685775"), Color("#846375"), Color("#ae7266"), Color("#695f7c")]
	var cloth := [AlpineArt.material(Color("#c92b52")), AlpineArt.material(Color("#ffb625")),
		AlpineArt.material(Color("#148b92"))]
	AlpineArt.ellipsoid(track, Vector3(0, -3.4, -15), Vector3(99, 0.6, 84), AlpineArt.material(Color("#2c9caa"), 0.24))
	for i in range(30):
		var angle := TAU * i / 30
		var radius: float = track.rng.randf_range(242, 315)
		var base := Vector3(cos(angle) * radius, -5, sin(angle) * radius)
		var height: float = track.rng.randf_range(82, 184)
		var width: float = track.rng.randf_range(62, 94)
		var rock := AlpineArt.material(colors[i % 4])
		var peak := AlpineArt.cone(track, base + Vector3.UP * height * 0.5, width, height, rock)
		peak.mesh.radial_segments = 7
		peak.mesh.material = rock
		var cap := AlpineArt.cone(track, base + Vector3.UP * height * 0.85, width * 0.31, height * 0.31, ice)
		cap.mesh.radial_segments = 7
		for side: float in [-1.0, 1.0]:
			var ridge := AlpineArt.cone(track, base + Vector3(side * width * 0.46, height * 0.28, 0), width * 0.58, height * 0.65, stone)
			ridge.mesh.radial_segments = 6
	for i in range(36):
		var frame: Transform3D = track.frame_at((i + 0.35) / 36.0)
		var side := 1 if i % 2 else -1
		var pos: Vector3 = frame.origin + frame.basis.x * side * (track.half_width + 1.8)
		var post := Node3D.new()
		track.add_child(post)
		post.position = pos
		post.rotation.y = frame.basis.get_euler().y
		AlpineArt.box(post, Vector3(0, 1.5, 0), Vector3(0.15, 3, 0.15), track.wood)
		for stripe in range(3):
			AlpineArt.box(post, Vector3(side * 0.65, 2.82 - stripe * 0.28, 0),
				Vector3(1.3, 0.28, 0.06), cloth[(i + stripe) % 3])
		var rock_pos: Vector3 = frame.origin + frame.basis.x * side * (track.outer_edge + 6)
		if track.nearest(rock_pos).distance > track.outer_edge + 5:
			rock_pos.y = track.ground_height(rock_pos) - 0.5
			var rock := AlpineArt.cone(track, rock_pos, 4, 4 + i % 6, stone, 1.7)
			rock.mesh.radial_segments = 6
			rock.rotation.z = side * 0.23

static func alpaca(actor: Node3D, index: int) -> void:
	actor.name = "Alpaca%d" % index
	var fleece := AlpineArt.material([Color("#fff2cd"), Color("#cd8351"), Color("#f8e1ca")][index])
	var face := AlpineArt.material(Color("#f4d8ad"))
	var dark := AlpineArt.material(Color("#372735"))
	var blanket := AlpineArt.material(Color("#cc2452"))
	var trim := AlpineArt.material(Color("#0b9b9f"))
	# Four hip pivots first, so the crossing animation can swing diagonal pairs.
	for x: float in [-0.29, 0.29]:
		for z: float in [-0.53, 0.53]:
			var hip := Node3D.new()
			actor.add_child(hip)
			hip.position = Vector3(x, 1.05, z)
			AlpineArt.cone(hip, Vector3(0, -0.45, 0), 0.11, 0.94, fleece, 0.18)
			AlpineArt.ellipsoid(hip, Vector3(0, -0.95, -0.03), Vector3(0.24, 0.21, 0.32), dark)
	AlpineArt.ellipsoid(actor, Vector3(0, 1.32, 0), Vector3(1.08, 1.13, 2.15), fleece)
	AlpineArt.ellipsoid(actor, Vector3(0, 1.54, 1.0), Vector3(0.36, 0.56, 0.48), fleece)
	AlpineArt.ellipsoid(actor, Vector3(0, 2.02, -0.83), Vector3(0.68, 1.95, 0.73), fleece).rotation.x = -0.19
	AlpineArt.ellipsoid(actor, Vector3(0, 2.9, -1.04), Vector3(0.88, 0.86, 0.95), fleece)
	AlpineArt.ellipsoid(actor, Vector3(0, 2.78, -1.42), Vector3(0.63, 0.47, 0.53), face)
	AlpineArt.ellipsoid(actor, Vector3(0, 2.86, -1.66), Vector3(0.2, 0.12, 0.1), dark)
	AlpineArt.ellipsoid(actor, Vector3(0, 3.2, -1.22), Vector3(0.87, 0.43, 0.68), fleece)
	for side: float in [-1, 1]:
		AlpineArt.ellipsoid(actor, Vector3(side * 0.37, 2.97, -1.26), Vector3.ONE * 0.16, dark)
		AlpineArt.cone(actor, Vector3(side * 0.26, 3.44, -0.96), 0.15, 0.67, fleece, 0.04).rotation.z = -side * 0.2
		AlpineArt.box(actor, Vector3(side * 0.5, 1.3, 0.04), Vector3(0.12, 0.92, 0.93), blanket)
		AlpineArt.box(actor, Vector3(side * 0.51, 1.04, 0.04), Vector3(0.13, 0.13, 0.94), trim)
		AlpineArt.box(actor, Vector3(side * 0.56, 1.43, 0.04), Vector3(0.05, 0.3, 0.3), face).rotation.x = PI / 4
	AlpineArt.ellipsoid(actor, Vector3(0, 1.73, 0.04), Vector3(1.11, 0.39, 1.02), blanket)
