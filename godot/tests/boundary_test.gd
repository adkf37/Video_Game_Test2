extends SceneTree

var failures := 0
var checks := 0

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, message: String) -> void:
	checks += 1
	if not ok:
		failures += 1
		push_error(message)

func _run() -> void:
	var settings: Node = root.get_node("GameState")
	settings.practice_run = true
	settings.race_mode = 1
	settings.breed = 0
	settings.breed2 = 3
	for course in range(RaceCatalog.COURSES.size()):
		settings.course = course
		settings.difficulty = course % 3
		var scene: Node = load("res://scenes/main/Main.tscn").instantiate()
		root.add_child(scene)
		current_scene = scene
		await physics_frame
		await physics_frame
		var race: Node = scene.get_node("RaceManager")
		var track: AlpineTrack = scene.get_node("Track")
		check(track.has_node("Guardrails"), track.course_name + " barrier mesh")
		race.start()
		race.items.set_physics_process(false)
		race.hazards.set_physics_process(false)
		for rival in race.rivals:
			rival.set_physics_process(false)
			rival.collision_layer = 0
		race.state = race.RaceState.RACING
		for index in range(2):
			var sled: CharacterBody3D = race.players[index]
			var side := 1.0 if index == 0 else -1.0
			# Exercise both shoulders on a climb in the Andes.
			var frame := track.frame_at(0.14 if course == RaceCatalog.ANDES else 0.035)
			var outward := frame.basis.x * side
			frame.origin += outward * (track.outer_edge - 2.0)
			frame.origin.y = track.ground_height(frame.origin)
			frame.basis = Basis.looking_at(outward, Vector3.UP)
			sled.reset_to(frame)
			var before := track.nearest(sled.position)
			var tracker: Node = race.player_trackers[index]
			tracker.rebase(before.progress)
			tracker.has_started = true
			tracker.lap_travel = 0.6
			sled.has_bone = true
			sled.current_speed = 20
			sled.drive_velocity = outward * 20
			sled.receive_impact(outward * 45)
			var label := "%s P%d " % [track.course_name, index + 1]
			for tick in range(6):
				await physics_frame
				check(track.nearest(sled.position).distance < track.outer_edge, label + "contained after knockback")
			var after := track.nearest(sled.position)
			check(after.distance > track.half_width and sled.offroad_cut == 2, label + "slides without teleporting")
			check((-sled.global_basis.z).dot(outward) < 0 and sled.current_speed > 0, label + "steers back inward")
			check(tracker.current_lap == 0 and absf(tracker.lap_travel - 0.6) < 0.01, label + "lap preserved")
			check(sled.has_bone and race.player_times[index] == race.elapsed_time, label + "inventory and time preserved")
		race.players[1].set_physics_process(false)
		race.players[1].collision_layer = 0
		await _drive_out(race.sled, track)
		scene.queue_free()
		await process_frame
	print("BOUNDARY RESULT: %d checks, %d failures" % [checks, failures])
	quit(0 if failures == 0 else 1)

func _drive_out(sled: CharacterBody3D, track: AlpineTrack) -> void:
	# Full throttle, no steering assist from the driver. Avoid riding the rail indefinitely.
	Input.action_press("p1_move_forward")
	for angle: float in [45.0, 90.0]:
		for side: float in [-1.0, 1.0]:
			var frame := track.frame_at(0.025)
			frame.origin += frame.basis.x * (track.half_width + 0.1) * side
			frame.basis = frame.basis.rotated(Vector3.UP, -side * deg_to_rad(angle))
			sled.reset_to(frame)
			sled.current_speed = SledTuning.MAX_SPEED
			sled.drive_velocity = -sled.global_basis.z * sled.current_speed
			var returned := false
			for tick in range(180):
				await physics_frame
				if track.nearest(sled.position).distance <= track.half_width:
					returned = true
					break
			var label := "%s angle %d side %d " % [track.course_name, angle, side]
			check(returned, label + "rejoins within three seconds")
			check(sled.current_speed > 0, label + "guardrails preserve speed")
	Input.action_release("p1_move_forward")
