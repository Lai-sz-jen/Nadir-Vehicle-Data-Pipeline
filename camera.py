import bpy, random, math
from mathutils import Vector, Quaternion
from config import VIEWPOINTS, CAM_LENS_RANGE, CAM_ROLL_DEG



def setup_camera():
    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    bpy.context.scene.camera = cam
    return cam

def pick_viewpoint():
    r = random.random(); acc = 0
    for w, name, tr, hr in VIEWPOINTS:
        acc += w
        if r <= acc:
            return name, tr, hr
    v = VIEWPOINTS[-1]; return v[1], v[2], v[3]

def randomize_camera(cam, center):
    """依視角régime隨機擺相機:傾角越大越斜、高度越低越像貼近地面的無人機視角"""
    name, tr, hr = pick_viewpoint()
    height = random.uniform(*hr)
    tilt   = math.radians(random.uniform(*tr))
    az     = random.uniform(0, 2*math.pi)
    horiz  = height * math.tan(tilt)   # 傾角換算成水平偏移
    cam.location = (center[0] + math.sin(az)*horiz,
                    center[1] - math.cos(az)*horiz,
                    height)
    look = Vector((center[0]+random.uniform(-4,4), center[1]+random.uniform(-4,4), 0))
    direction = look - Vector(cam.location)
    quat = direction.to_track_quat('-Z', 'Y')
    roll = math.radians(random.uniform(-CAM_ROLL_DEG, CAM_ROLL_DEG))
    quat = quat @ Quaternion((0, 0, 1), roll)   # 疊加輕微側傾
    cam.rotation_euler = quat.to_euler()
    cam.data.lens = random.uniform(*CAM_LENS_RANGE)
    return name