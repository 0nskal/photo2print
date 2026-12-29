title("Rubber duck")

height = param("height", 70.0, 40, 140, "Overall height")
head_d = param("head_d", 38.6, 35, 41, "Head size (at 70 mm height)")
beak_l = param("beak_l", 10.5, 8, 13, "Beak length (at 70 mm height)")
wing_h = param("wing_h", 1.5, 0.8, 2.5, "Wing relief (at 70 mm height)")
eye_h = param("eye_h", 7.4, 5, 9, "Eye height (at 70 mm height)")

# Everything is modelled at 70 mm height, then scaled as a whole
k = height / 70.0
R = head_d / 2.0
hs = R / 19.3
HY = -11.0
HZ = 70.0 - R


def duck(x, y, z):
    # plump body with a wide base, full breast and full rear
    b = d_egg(x, y, z, (0, -2, 14), (21, 27, 22))
    breast = d_egg(x, y, z, (0, -12, 22), (18.5, 17, 16))
    rear = d_egg(x, y, z, (0, 10, 15), (19, 17.5, 18))
    # broad, blunt tail: wider across than it is thick
    tail = d_rod(x * 0.72, y, z, (0, 12, 23), (0, 25.3, 40.3), 14, 5.2)
    b = smin(b, breast, 4)
    b = smin(b, rear, 4)
    b = smin(b, tail, 7)

    # raised wings that follow the body surface, rounded in front, narrow behind
    a = math.radians(28)
    dy = y - 7
    dz = z - 21.5
    u = dy * math.cos(a) + dz * math.sin(a)
    v = -dy * math.sin(a) + dz * math.cos(a)
    w = 10 * (1 - 0.42 * np.clip(u / 17.5, -1, 1))
    m = 1 - (u / 17.5) ** 2 - (v / w) ** 2
    t = np.clip(m / 0.3, 0, 1)
    t = t * t * (3 - 2 * t)
    side = np.clip((np.abs(x) - 5) / 8.0, 0, 1)
    side = side * side * (3 - 2 * side)
    b = b - wing_h * t * side

    # round head with a clear crease at the neck
    head = d_ball(x, y, z, (0, HY, HZ), R)
    return smin(b, head, 2)


body = field(duck, (-28, -36, -10), (28, 37, 73), step=0.5)
body = body - box(120, 120, 20).translate([0, 0, -20])


def beak_shape(x, y, z):
    # coordinates relative to the head centre, upper lip lifts slightly at the tip
    t = np.clip(-17 - y, 0, 20)
    up = d_egg(x, y, z - 0.018 * t ** 2, (0, -17, 2.8), (10.3, beak_l, 6.2))
    low = d_egg(x, y, z, (0, -16.5, -4), (9.2, beak_l - 0.6, 5.6))
    root = d_egg(x, y, z, (0, -15, -0.3), (11, 7, 9.8))
    return smin(smin(up, low, 2), root, 2.5)


beak = field(beak_shape, (-14, -33, -14), (14, -4, 15), step=0.35)
beak = beak.scale([hs, hs, hs]).translate([0, HY, HZ])


def make_eye(s):
    a = math.radians(62)
    dx = s * math.sin(a)
    dy = -math.cos(a)
    turn = math.degrees(math.atan2(dy, dx))
    e = ellipsoid(1.5, eye_h * 0.41, eye_h / 2.0).rotate([0, 0, turn])
    d = R - 0.6
    return e.translate([dx * d, HY + dy * d, HZ + 0.8])


eyes = make_eye(-1) + make_eye(1)

part("Body", body.scale([k, k, k]), color="#f8c40e")
part("Beak", beak.scale([k, k, k]), color="#e2584e")
part("Eyes", eyes.scale([k, k, k]), color="#141210")

photo_view(-65, 6)

step("Stand the duck upright on its flat base and add a brim of about 4 mm for a firm hold.")
step("Turn on supports for the underside of the beak. The slicer may also add a few under the back of the head and tail.")
step("Print in PLA with 0.12 to 0.16 mm layers, 3 walls and 10 to 15 percent infill.")
step("Use yellow, coral and black filament on a multi-colour printer, or print it all in yellow and paint the beak and eyes.")