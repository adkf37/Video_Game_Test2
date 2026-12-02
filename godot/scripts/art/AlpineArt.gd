class_name AlpineArt
extends RefCounted
## Shared procedural geometry for the trail, teams and spectators.
static var round_shape: SphereMesh
static func material(color: Color, roughness: float = 0.9) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mat.roughness = roughness
	return mat

static func mesh(parent: Node3D, shape: Mesh, pos: Vector3, mat: Material) -> MeshInstance3D:
	var item := MeshInstance3D.new()
	item.mesh = shape
	item.material_override = mat
	parent.add_child(item)
	item.position = pos
	return item

static func box(parent: Node3D, pos: Vector3, size: Vector3, mat: Material) -> MeshInstance3D:
	var shape := BoxMesh.new()
	shape.size = size
	return mesh(parent, shape, pos, mat)

static func ellipsoid(parent: Node3D, pos: Vector3, size: Vector3, mat: Material) -> MeshInstance3D:
	if not round_shape:
		round_shape = SphereMesh.new()
		round_shape.radial_segments = 24
		round_shape.rings = 12
		round_shape.radius = 0.5
		round_shape.height = 1.0
	var item := mesh(parent, round_shape, pos, mat)
	item.scale = size
	return item

static func cone(parent: Node3D, pos: Vector3, radius: float, height: float, mat: Material, top: float = 0.0) -> MeshInstance3D:
	var shape := CylinderMesh.new()
	shape.top_radius = top
	shape.bottom_radius = radius
	shape.height = height
	shape.radial_segments = 20
	return mesh(parent, shape, pos, mat)

static func beam(parent: Node3D, from: Vector3, to: Vector3, thickness: float, mat: Material) -> MeshInstance3D:
	var item := box(parent, (from + to) * 0.5, Vector3(thickness, thickness, from.distance_to(to)), mat)
	var direction := (to - from).normalized()
	var up := Vector3.FORWARD if absf(direction.dot(Vector3.UP)) > 0.999 else Vector3.UP
	# Endpoints are local to the parent, including already-rotated moving sleds.
	item.basis = Basis.looking_at(direction, up)
	return item

# Salmon silhouette shared by the trail pickup and the musher's fishing line.
static func make_salmon() -> Node3D:
	var fish := Node3D.new()
	var scales := material(Color("#f0795b"))
	var fins := material(Color("#ad4338"))
	var eye := material(Color("#192f3a"))
	ellipsoid(fish, Vector3.ZERO, Vector3(1.22, 0.58, 0.42), scales)
	for side: float in [-1, 1]:
		var fin := ellipsoid(fish, Vector3(-0.65, side * 0.13, 0), Vector3(0.45, 0.18, 0.12), fins)
		fin.rotation.z = -side * 0.65
		ellipsoid(fish, Vector3(0.36, 0.08, side * 0.16), Vector3.ONE * 0.09, eye)
	return fish

static func add_grain(mat: StandardMaterial3D) -> void:
	var picture := Image.create(64, 64, false, Image.FORMAT_RGB8)
	var random := RandomNumberGenerator.new()
	random.seed = 1234
	for y in range(64):
		for x in range(64):
			var shade := random.randf_range(0.87, 1.0)
			picture.set_pixel(x, y, Color(shade, shade, shade))
	picture.generate_mipmaps()
	mat.albedo_texture = ImageTexture.create_from_image(picture)
