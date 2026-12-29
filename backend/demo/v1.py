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
    # plump body, full breast and upturned tail
    b = d_egg(x, y, z, (0, -2, 16), (21, 27, 20))
    breast = d_egg(x, y, z, (0, -12, 22), (18.5, 17, 16))
    tail = d_rod(x, y, z, (0, 13, 23), (0, 27, 41), 14, 4)
    b = smin(b, breast, 4)
    b = smin(b, tail, 6)

    # raised wings that follow the body surface, rounded in front, narrow behind
    a = math.radians(28)
    dy = y - 9
    dz = z - 21.5
    u = dy * math.cos(a) + dz * math.sin(a)
    v = -dy * math.sin(a) + dz * math.cos(a)
    w = 9.5 * (1 - 0.45 * np.clip(u / 17.0, -1, 1))
    m = 1 - (u / 17.0) ** 2 - (v / w) ** 2
    t = np.clip(m / 0.28, 0, 1)
    t = t * t * (3 - 2 * t)
    side = np.clip((np.abs(x) - 4) / 5.0, 0, 1)
    b = b - wing_h * t * side

    # round head with a clear crease at the neck
    head = d_ball(x, y, z, (0, HY, HZ), R)
    return smin(b, head, 2)


body = field(duck, (-28, -36, -7), (28, 37, 73), step=0.6)
body = body - box(120, 120, 20).translate([0, 0, -20])


def beak_shape(x, y, z):
    # coordinates relative to the head centre, lips spread apart at the tip
    t = np.clip(-17 - y, 0, 20)
    up = d_egg(x, y, z - 0.025 * t ** 2, (0, -17, 2.8), (10, beak_l, 5.2))
    low = d_egg(x, y, z + 0.012 * t ** 2, (0, -16.5, -4), (8.6, beak_l - 1, 4.8))
    root = d_egg(x, y, z, (0, -15, -0.3), (10.5, 6.5, 9.4))
    return smin(smin(up, low, 1.2), root, 2)


beak = field(beak_shape, (-13, -33, -13), (13, -5, 14), step=0.35)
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