import bpy, random
from config import GROUND_BUMP


def mat_principled(name, colA, colB=None, roughness=1.0, metallic=0.0, noise_scale=12.0):
    mat = bpy.data.materials.new(name); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out  = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if colB is None:
        bsdf.inputs["Base Color"].default_value = (*colA, 1)
    else:
        texco   = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Location"].default_value = (random.uniform(0,50), random.uniform(0,50), 0)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = noise_scale
        ramp  = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*colA, 1)
        ramp.color_ramp.elements[1].color = (*colB, 1)
        nt.links.new(texco.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        # 表面凹凸:讓地表/作物不再是平面著色,能吃到光影細節
        if GROUND_BUMP > 0:
            fine = nt.nodes.new("ShaderNodeTexNoise")
            fine.inputs["Scale"].default_value = noise_scale * 6
            fine.inputs["Detail"].default_value = 4
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = GROUND_BUMP
            nt.links.new(mapping.outputs["Vector"], fine.inputs["Vector"])
            nt.links.new(fine.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat