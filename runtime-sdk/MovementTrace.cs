using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Reflection.Emit;
using System.Runtime.InteropServices;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;

// Game hooks record values. The stand-only driver can hold its exit to measure the followers' landing.
internal static class MovementTrace
{
    private sealed class Member
    {
        internal string Role = "";
        internal int Id;
        internal CharacterController Body = null!;
        internal bool Airborne;
        internal float Ground;
        internal Vector3 Position => Body.transform.position;
    }

    private static readonly Dictionary<int, Member> members = new(), units = new(), bodies = new();
    private static readonly Dictionary<IntPtr, Member> collisions = new();
    private static StreamWriter writer = null!;
    private static ManualLogSource audit = null!;
    private static bool namedBackend;
    private static FieldInfo phase = null!, device = null!, active = null!, ground = null!, root = null!;
    private static PropertyInfo boosting = null!, offset = null!;
    private static Member? walker, physics, leader;
    private static int leg = -1, seq;
    private static float settlingSince = -1;
    [DllImport("kernel32.dll")] private static extern uint GetCurrentThreadId();

    internal static void Install(Harmony h, string path, ManualLogSource log)
    {
        audit = log;
        var stand = Assembly.Load("SvsStandSaves").GetType("SvsStand.ExplorationProbe", true)!;
        var mod = Assembly.Load("SvsFix");
        var flight = mod.GetType("SvsFix.FieldFlight", true)!;
        var trail = mod.GetType("SvsFix.FlightTrail", true)!;
        var appearance = mod.GetType("SvsFix.FieldHdd+Appearance", true)!;
        phase = AccessTools.Field(stand, "cameraLeg");
        device = AccessTools.Field(stand, "cameraPad");
        active = AccessTools.Field(flight, "active");
        ground = AccessTools.Field(flight, "ground");
        boosting = AccessTools.Property(flight, "Boosting");
        root = AccessTools.Field(appearance, "root");
        offset = AccessTools.Property(appearance, "DisplayOffset");
        writer = new StreamWriter(new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.Read), new System.Text.UTF8Encoding(false), 65536);
        writer.WriteLine("seq\tframe\tfixed_s\tin_fixed\ttid\tleg\trole\tmember_id\tevent\tax\tay\taz\tbx\tby\tbz\tv\tw");
        writer.Flush();
        AppDomain.CurrentDomain.ProcessExit += (_, _) => writer.Flush();
        void Hook(Type type, string method, string? before = null, string? after = null)
        {
            HarmonyMethod? Observer(string? name, int priority) => name == null ? null :
                new HarmonyMethod(typeof(MovementTrace), name) { priority = priority };
            var original = AccessTools.DeclaredMethod(type, method) ?? throw new MissingMethodException(type.FullName, method);
            h.Patch(original, prefix: Observer(before, Priority.First), postfix: Observer(after, Priority.Last));
            log.LogInfo($"MOVEMENT HOOK {type.FullName}.{method}");
        }
        Hook(stand, "CameraControls", nameof(StartInput), nameof(Input));
        Hook(stand, "FlyCameraRoute", nameof(WaitForFollowers));
        Hook(typeof(MapMoveWalkPad), "DelegateMove", nameof(Walk), nameof(WalkDone));
        Hook(typeof(MapMoveUnitChase), "DelegateMove", nameof(Chase));
        Hook(typeof(MapMovePoint), "DelegateMove", nameof(Point), nameof(PointDone));
        Hook(typeof(MapMovePointRoute), "DelegateMove", nameof(PointRoute));
        Hook(typeof(MapUnitBaseComponent), "Update", nameof(UnitUpdate), nameof(UnitUpdated));
        Hook(typeof(MapUnitTypeFriendComponent), "Update", nameof(FriendUpdate), nameof(FriendUpdated));
        Hook(typeof(GameInput), "Update", after: nameof(InputCache));
        Hook(typeof(GameInput), "GetStickL", after: nameof(Stick));
        Hook(typeof(GameInput), "GetStickLX", after: nameof(StickX));
        Hook(typeof(GameInput), "GetStickLY", after: nameof(StickY));
        Hook(typeof(LibInput), "GetStickL", after: nameof(LibStick));
        Hook(typeof(LibInput), "get_StickL", after: nameof(BackendStick));
        Hook(typeof(MapUnitBaseComponent), "MoveVector", nameof(MoveVector), nameof(MovedVector));
        Hook(typeof(MapUnitCollision), "SetMoveVector", nameof(SetVector));
        Hook(typeof(MapUnitCollision), "LateUpdate", nameof(CollisionLate), nameof(CollisionLateDone));
        Hook(typeof(MapUnitCollisionCharacterControllerComponent), "LateUpdate", nameof(DriverLate), nameof(DriverLateDone));
        Hook(typeof(MapUnitTypeFriendComponent), "AiGetUnitControlPosition", after: nameof(AiPosition));
        Hook(typeof(MapUnitTypeFriendComponent), "AiSetGoal", nameof(AiGoal));
        Hook(typeof(MapUnitCollisionCharacterControllerComponent), "FixedUpdate", nameof(Fixed), nameof(FixedDone));
        Hook(flight, "RunPhysics", after: nameof(FlightDone));
        Hook(flight, "ReadAxis", after: nameof(Axis));
        Hook(flight, "ReadDash", after: nameof(Dash));
        Hook(flight, "Bind", after: nameof(Bound));
        Hook(flight, "EndFlight", after: nameof(Ended));
        // Il2CppInterop failed on the native ref/out hook in this build. Sample the managed caller's actual locals.
        h.Patch(AccessTools.DeclaredMethod(flight, "RunPhysics"),
            transpiler: new HarmonyMethod(typeof(MovementTrace), nameof(ObservePreviousResult)));
        Hook(typeof(MapUnitCollision), "UpdateAfter", nameof(After));
        Hook(typeof(CharacterController), "Move", nameof(Capsule), nameof(CapsuleDone));
        Hook(trail, "Record", nameof(Record));
        Hook(trail, "Start", nameof(TrailStart));
        Hook(trail, "At", after: nameof(Target));
        Hook(trail, "ClosestAhead", after: nameof(Progress));
        Hook(appearance, "Present", after: nameof(Present));
        Hook(mod.GetType("SvsFix.FieldHdd", true)!, "LateUpdate", nameof(Late), nameof(LateDone));
        log.LogInfo("MOVEMENT READY");
    }

    private static bool WaitForFollowers(float __1)
    {
        if (leg < 22) return true;
        bool friendsFlying = false;
        foreach (var m in members.Values)
        {
            if (m.Role == "leader" && m.Airborne) return true;
            if (m.Role != "leader" && m.Airborne) friendsFlying = true;
        }
        if (settlingSince < 0)
        {
            settlingSince = __1;
            Row(null, "settle.begin", v: friendsFlying ? 1 : 0);
        }
        // Keep the last LT packet and the normal player loop. The timeout makes a stuck follower visible.
        if (friendsFlying && __1 - settlingSince < 8f) return false;
        return true;
    }

    private static void StartInput(object __instance)
    {
        leg = (int)phase.GetValue(__instance)!;
        if (members.Count != 0) return;
        var dungeon = DungeonMain.GetDungeonMain();
        int follower = 0;
        foreach (var member in dungeon.unit_party_list_)
        {
            var unit = member.GetRpgUnit();
            var body = member.GetComponentInChildren<CharacterController>();
            var actor = new Member { Id = member.GetInstanceID(), Body = body,
                Role = member == dungeon.unit_control_ ? "leader" : "follower" + (++follower) };
            members.Add(actor.Id, actor);
            units.Add(unit.GetInstanceID(), actor);
            bodies.Add(body.GetInstanceID(), actor);
            collisions.Add(member.collision_.Pointer, actor);
            if (actor.Role == "leader") leader = actor;
            Row(actor, "identity", actor.Position, default, unit.GetCharaData().BaseModelNum, unit.GetCharaData().TransModelNum);
        }
    }

    private static void Input(object __instance)
    {
        var pad = (Gamepad)device.GetValue(__instance)!;
        var stick = pad.leftStick.ReadValue();
        Row(null, "device", new Vector3(stick.x, stick.y, pad.rightStick.ReadValue().x),
            new Vector3(pad.rightTrigger.ReadValue(), pad.leftTrigger.ReadValue(), pad.leftStickButton.isPressed ? 1 : 0),
            pad.deviceId, Gamepad.current?.deviceId == pad.deviceId ? 1 : 0);
        writer.Flush();
        if (leg >= 23 && !pad.leftTrigger.isPressed) leg = -1;
    }

    private static void Row(Member? actor, string name, Vector3 a = default, Vector3 b = default, float v = 0, float w = 0)
    {
        if (leg < 0) return;
        writer.WriteLine(string.Create(CultureInfo.InvariantCulture,
            $"{++seq}\t{Time.frameCount}\t{Time.fixedTimeAsDouble:F6}\t{(Time.inFixedTimeStep ? 1 : 0)}\t{GetCurrentThreadId()}\t{leg}\t{actor?.Role ?? "-"}\t{actor?.Id ?? 0}\t{name}\t{a.x:F6}\t{a.y:F6}\t{a.z:F6}\t{b.x:F6}\t{b.y:F6}\t{b.z:F6}\t{v:F6}\t{w:F6}"));
        if ((seq & 4095) == 0) writer.Flush();
    }
    private static Member? Find(MapUnitBaseComponent unit) =>
        leg >= 0 && unit != null && members.TryGetValue(unit.GetInstanceID(), out var m) ? m : null;
    private static Member? Find(MapUnitCollision collision) =>
        leg >= 0 && collisions.TryGetValue(collision.Pointer, out var m) ? m : null;

    private static void Walk(MapUnitBaseComponent __0) { walker = Find(__0); if (walker != null) Row(walker, "walk.begin"); }
    private static void WalkDone(bool __result) { if (walker != null) Row(walker, "walk.end", v: __result ? 1 : 0); walker = null; }
    private static void Chase(MapUnitBaseComponent __0) { if (Find(__0) is {} m) Row(m, "chase"); }
    private static void Point(MapMovePoint __instance, MapUnitBaseComponent __0)
    { if (Find(__0) is {} m) Row(m, "point.begin", __instance.point_goal_, m.Position, __instance.speed_); }
    private static void PointDone(MapUnitBaseComponent __0) { if (Find(__0) is {} m) Row(m, "point.end"); }
    private static void PointRoute(MapUnitBaseComponent __0) { if (Find(__0) is {} m) Row(m, "point.route"); }
    private static void UnitUpdate(MapUnitBaseComponent __instance) { if (Find(__instance) is {} m) Row(m, "unit.begin"); }
    private static void UnitUpdated(MapUnitBaseComponent __instance) { if (Find(__instance) is {} m) Row(m, "unit.end"); }
    private static void FriendUpdate(MapUnitTypeFriendComponent __instance)
    { if (leg >= 0 && Find(__instance.unit_base_) is {} m) Row(m, "friend.begin", __instance.ai_goal_position_, __instance.move_point_?.point_goal_ ?? default); }
    private static void FriendUpdated(MapUnitTypeFriendComponent __instance)
    { if (leg >= 0 && Find(__instance.unit_base_) is {} m) Row(m, "friend.end", __instance.ai_goal_position_, __instance.move_point_?.point_goal_ ?? default); }
    private static void InputCache(GameInput __instance)
    {
        if (leg < 0) return;
        var pad = Gamepad.current;
        var live = pad?.leftStick.ReadValue() ?? default;
        var cached = __instance.stick_l_;
        if (!namedBackend)
        {
            audit.LogInfo($"MOVEMENT BACKEND {__instance.lib_input_?.GetIl2CppType()?.FullName}, pad={pad?.deviceId}");
            namedBackend = true;
        }
        Row(null, "input.cache", new Vector3(cached.x,cached.y,0), new Vector3(live.x,live.y,0), pad?.deviceId ?? -1);
    }
    private static void BackendStick(Vector2 __result) => Row(null, "backend.stick", new Vector3(__result.x,__result.y,0));
    private static void Stick(Vector2 __result) => Row(walker, "stick", new Vector3(__result.x, __result.y, 0));
    private static void StickX(float __result) => Row(walker, "stick.x", v: __result);
    private static void StickY(float __result) => Row(walker, "stick.y", v: __result);
    private static void LibStick(Vector2 __result) => Row(walker, "lib.stick", new Vector3(__result.x,__result.y,0));
    private static void MoveVector(MapUnitBaseComponent __instance, Vector3 __0, bool __1, float __2)
    { if (Find(__instance) is {} m) Row(m, "move.vector", __0, v: __1 ? 1 : 0, w: __2); }
    private static void MovedVector(MapUnitBaseComponent __instance)
    { if (Find(__instance) is {} m) Row(m, "move.queued", __instance.collision_.move_vector_request_, __instance.collision_.move_vector_); }
    private static void SetVector(MapUnitCollision __instance, Vector3 __0) { if (Find(__instance) is {} m) Row(m, "set.vector", __0); }
    private static void CollisionFields(MapUnitCollision c, string name)
    { if (c != null && Find(c) is {} m) Row(m, name, c.move_vector_, c.move_vector_request_); }
    private static void CollisionLate(MapUnitCollision __instance) => CollisionFields(__instance, "collision.late.begin");
    private static void CollisionLateDone(MapUnitCollision __instance) => CollisionFields(__instance, "collision.late.end");
    private static void DriverLate(MapUnitCollisionCharacterControllerComponent __instance)
    { if (leg>=0) CollisionFields(__instance.collision_, "driver.late.begin"); }
    private static void DriverLateDone(MapUnitCollisionCharacterControllerComponent __instance)
    { if (leg>=0) CollisionFields(__instance.collision_, "driver.late.end"); }
    private static void AiPosition(MapUnitTypeFriendComponent __instance, Vector3 __result)
    {
        if (leg >= 0 && leader != null && Find(__instance.unit_base_) is {} m)
            Row(m, "ai.leader", __result, leader.Position, leader.Ground, leader.Airborne ? 1 : 0);
    }
    private static void AiGoal(MapUnitTypeFriendComponent __instance, Vector3 __0, float __1)
    { if (leg >= 0 && Find(__instance.unit_base_) is {} m) Row(m, "ai.goal", __0, v: __1); }
    private static void Fixed(MapUnitCollisionCharacterControllerComponent __instance)
    {
        physics = leg < 0 || __instance.collision_ == null ? null : Find(__instance.collision_);
        if (physics == null) return;
        Row(physics, "fixed.begin", physics.Position, __instance.collision_.move_vector_request_);
        CollisionFields(__instance.collision_, "fixed.current");
    }
    private static void FixedDone() { if (physics != null) Row(physics, "fixed.end", physics.Position); physics = null; }
    private static void FlightDone(object __instance, bool __result)
    {
        if (physics == null) return;
        physics.Airborne = (bool)active.GetValue(__instance)!;
        physics.Ground = (float)ground.GetValue(__instance)!;
        Row(physics, "flight.return", physics.Position,
            v: __result ? 1 : 0, w: physics.Airborne ? ((bool)boosting.GetValue(__instance)! ? 2 : 1) : 0);
    }
    private static void Axis(float __result) { if (physics != null) Row(physics, "axis", v: __result); }
    private static void Dash(bool __result) { if (physics != null) Row(physics, "dash", v: __result ? 1 : 0); }
    private static void Bound(MapUnitBaseComponent __0, int __2, bool __3)
    { if (Find(__0) is {} m) Row(m, "bind", v: __2, w: __3 ? 1 : 0); }
    private static void Ended() { if (physics != null) Row(physics, "end.flight", physics.Position); }
    private static void TrailStart(Vector3 __0) { if (physics != null) Row(physics, "trail.start", __0); }
    private static void Late() => Row(null, "late.begin");
    private static void LateDone() => Row(null, "late.end");
    private static IEnumerable<CodeInstruction> ObservePreviousResult(IEnumerable<CodeInstruction> instructions)
    {
        var il = new List<CodeInstruction>(instructions);
        int sites = 0;
        for (int i = 0; i < il.Count; i++)
        {
            yield return il[i];
            if (il[i].operand is not MethodInfo m || m.DeclaringType != typeof(MapUnitCollision) || m.Name != "UpdatePrevious") continue;
            var origin = il[i-4]; var target = il[i-3];
            if (origin.opcode != OpCodes.Ldloca_S || target.opcode != OpCodes.Ldloca_S ||
                il[i-2].opcode != OpCodes.Ldloca_S || il[i-1].opcode != OpCodes.Ldloc_S)
                throw new InvalidOperationException("Unexpected RunPhysics IL at UpdatePrevious.");
            yield return new CodeInstruction(OpCodes.Dup);
            yield return new CodeInstruction(OpCodes.Ldloc, origin.operand);
            yield return new CodeInstruction(OpCodes.Ldloc, target.operand);
            yield return new CodeInstruction(OpCodes.Call, AccessTools.DeclaredMethod(typeof(MovementTrace), nameof(Previous)));
            sites++;
        }
        if (sites != 1) throw new InvalidOperationException("Expected one RunPhysics/UpdatePrevious site.");
    }
    private static void Previous(bool ok, Vector3 origin, Vector3 target)
    { if (physics != null) Row(physics, "previous", origin, target, ok ? 1 : 0, Time.fixedDeltaTime); }
    private static void After(MapUnitCollision __instance) { if (Find(__instance) is {} m) Row(m, "after", m.Position); }
    private static void Capsule(CharacterController __instance, Vector3 __0)
    { if (leg >= 0 && bodies.TryGetValue(__instance.GetInstanceID(), out var m)) Row(m, "capsule.begin", m.Position, __0); }
    private static void CapsuleDone(CharacterController __instance, CollisionFlags __result)
    { if (leg >= 0 && bodies.TryGetValue(__instance.GetInstanceID(), out var m)) Row(m, "capsule.end", m.Position, v: (int)__result); }
    private static void Record(Vector3 __0, float __1) { if (physics != null) Row(physics, "trail.record", __0, v: __1); }
    private static void Target(float __0, Vector3 __result) { if (physics != null) Row(physics, "trail.at", __result, v: __0); }
    private static void Progress(Vector3 __0, float __1, float __2, float __result)
    { if (physics != null) Row(physics, "trail.progress", __0, new Vector3(__1, __2, __result)); }
    private static void Present(object __instance, RpgUnit __3, bool __result)
    {
        if (leg < 0 || !__result || __3 == null || !units.TryGetValue(__3.GetInstanceID(), out var m) ||
            root.GetValue(__instance) is not GameObject view || view == null) return;
        var stock = __3.GetModelObject().transform.position;
        var shown = view.transform.position;
        var correction = (Vector3)offset.GetValue(__instance)!;
        Row(m, "present", stock, shown, (shown - stock - correction).magnitude, correction.magnitude);
    }
}
