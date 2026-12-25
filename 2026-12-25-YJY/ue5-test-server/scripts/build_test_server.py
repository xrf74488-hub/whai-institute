# 文华学院《红枫校园模拟器》测试服构建脚本（V3 次世代电影写实渲染版）
# 功能：
# 1. 从 index-v47.html 读取全部原始建筑锚点（坐标、旋转角、基底标高、外包尺寸）
# 2. 解析「主建筑模型/*.glb」，计算折痕角平滑顶点法线（40°以内丝滑曲面、硬角锐利保留）并自动归类 10 类材质 ID
# 3. 精准校准 31 组全校建筑朝向与落位，打包为高速加载的 assets/new_models.bin.gz (31B/tri)
# 4. 注入 V3 次世代渲染引擎：8 层 512×512 硬件各向异性 PBR 贴图阵列（Albedo+Roughness & Sobel Normal+AO）、
#    3D 窗户室内视差映射、Instanced 真实锯齿红枫/香樟叶簇树冠、体积云晴空金秋光照、HDR 离屏 FBO + 深度 SSAO
#    接触阴影 + 选择性 Bloom 辉光 + CAS 微锐化 + AgX 电影级调色，以及鼠标视角、视线飞行背包与天气/画质实时切换
import os, io, re, json, gzip, base64, struct, math, shutil, hashlib
from pathlib import Path
import numpy as np
from PIL import Image
from v3_renderer import V3_SCENE_SHADER_HELPER, V3_SKY_FS, V3_ACTOR_FS, V3_ENGINE_JS

V47_SRC   = Path(r'C:\Users\郁济源\Downloads\index-v47.html')
MAIN_DIR  = Path(r'C:\Users\郁济源\Desktop\精细化渲染\主建筑模型')
OUT_DIR   = Path(r'C:\Users\郁济源\.gemini\antigravity\scratch\whai-test-server')
ASSETS    = OUT_DIR / 'assets'

# ----------------------------------------------------------------------
# 1. GLB 解析器 + 10 类物理材质分类器 (matId)
# ----------------------------------------------------------------------
# matId 编码表：
#  1 = 红砖 / 陶土砖 (错缝砖纹 + 砂浆凹缝法线凹凸)
#  2 = 干挂石材 / 灰瓷砖 / 混凝土 / 粉刷墙 (石板分格缝 + 微颗粒 + 墙脚风化)
#  3 = 建筑幕墙玻璃 (菲涅尔天空云层反射 + 太阳 GGX 高光 + 室内纵深 + 夜间暖灯)
#  4 = 铝型材 / 钢构 / 深灰金属窗框与栏杆 (高金属度 + 锐利 GGX 高光)
#  5 = 鎏金铭牌 / 青铜雕塑 / 红色牌匾 (金铜金属光泽 + 夜间微自发光)
#  6 = 屋顶瓦片 / 坡屋顶 / 屋面 (瓦楞凹凸法线 + 哑光质感)
#  7 = 明黄 / 彩色建筑涂料饰带 (半哑光细腻建筑漆面)
#  8 = 红枫 / 爬山虎 / 绿植 (背光次表面透光 + 有机叶丛渐变)
#  9 = 实木 (木纹条带 + 温润哑光)
# 10 = 深色抛光花岗岩 / 大理石 (低粗糙度光泽反射)
COMP_DTYPE = {
    5120: np.int8, 5121: np.uint8, 5122: np.int16,
    5123: np.uint16, 5125: np.uint32, 5126: np.float32
}
TYPE_NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}

def classify_material(mat_name: str, mesh_name: str, rgb) -> int:
    s = (mat_name + ' ' + mesh_name).lower()
    r, g, b = rgb
    # 3: 玻璃幕墙（优先识别名称，再兜底蓝灰窗色）
    if any(k in s for k in ('glass', '玻璃', '幕墙', '窗玻', 'lcd')):
        return 3
    # 5: 鎏金字/铭牌/青铜/红牌匾
    if any(k in s for k in ('gold', 'letter', 'bronze', 'patina', '铭牌', 'sign', 'crimson', 'mark', 'railred', 'ochre')):
        return 5
    # 6: 屋顶瓦片与屋面
    if any(k in s for k in ('clay_roof', 'slate_roof', 'roof', '瓦', '屋顶', '屋面')):
        return 6
    # 8: 爬山虎/红枫/绿植
    if any(k in s for k in ('iv0', 'iv1', 'iv2', 'iv3', 'iv4', '爬山虎', 'pine', 'lotus', 'bamboo', 'turf', '叶', '草')):
        return 8
    # 10: 抛光黑花岗岩
    if any(k in s for k in ('granite_blk', '花岗岩', 'rock')):
        return 10
    # 9: 实木
    if any(k in s for k in ('oak', 'stem', '木')):
        return 9
    # 4: 金属窗框/栏杆/钢构
    if any(k in s for k in ('alum', 'steel', 'trim', 'dark', 'lead', 'black', 'shade', 'hoop_', '铁', '钢', '栏杆', '护栏')):
        return 4
    # 7: 明黄/彩漆/商铺灯箱
    if any(k in s for k in ('yellow', 'canopy', 'shop_', 'sign_blue', 'rim_orange', 'paint')):
        return 7
    # 1: 红砖 / 陶土砖 / 珊瑚红砖墙
    if any(k in s for k in ('brick', 'clay', 'tile', 'red', 'coral', 'wall', '红砖', '陶土')):
        return 1
    # 2: 石材 / 瓷砖 / 混凝土 / 粉刷墙
    if any(k in s for k in ('white', 'stone', 'porcelain', 'grey', 'pave', 'cement', 'base', 'sill', 'hue', 'taupe', 'brow', 'retaining', 'lime_white')):
        return 2
    # 按颜色兜底自动识别，绝不漏网
    if b > r * 1.18 and b > 0.25 and g > r * 1.05:
        return 3  # 蓝灰玻璃
    if r > g * 1.32 and r > 0.42 and b < 0.36:
        return 1  # 红砖
    if max(r, g, b) < 0.26:
        return 4  # 深色金属
    return 2      # 默认干挂石材/粉刷墙

def mat4_trs(t=(0,0,0), r=(0,0,0,1), s=(1,1,1)):
    x, y, z, w = r
    M = np.array([
        [1 - 2*(y*y+z*z), 2*(x*y - z*w),   2*(x*z + y*w),   0],
        [2*(x*y + z*w),   1 - 2*(x*x+z*z), 2*(y*z - x*w),   0],
        [2*(x*z - y*w),   2*(y*z + x*w),   1 - 2*(x*x+y*y), 0],
        [0, 0, 0, 1]
    ], dtype=np.float64)
    S = np.diag([s[0], s[1], s[2], 1.0])
    T = np.eye(4, dtype=np.float64); T[:3, 3] = t
    return T @ M @ S

def read_accessor(gltf, bin_buf, acc_idx):
    acc = gltf['accessors'][acc_idx]
    bv = gltf['bufferViews'][acc['bufferView']]
    dtype = COMP_DTYPE[acc['componentType']]
    ncomp = TYPE_NCOMP[acc['type']]
    count = acc['count']
    byte_off = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = bv.get('byteStride', 0)
    item_sz = np.dtype(dtype).itemsize * ncomp
    if stride and stride != item_sz:
        raw = np.frombuffer(bin_buf, dtype=np.uint8, offset=byte_off, count=stride * count).reshape(count, stride)
        arr = np.frombuffer(raw[:, :item_sz].tobytes(), dtype=dtype).reshape(count, ncomp)
    else:
        arr = np.frombuffer(bin_buf, dtype=dtype, offset=byte_off, count=count * ncomp)
        if ncomp > 1:
            arr = arr.reshape(count, ncomp)
    return arr

def material_rgb_and_name(gltf, bin_buf, mat_idx, tex_cache):
    if mat_idx is None:
        return (0.78, 0.76, 0.73), ''
    m = gltf['materials'][mat_idx]
    mname = m.get('name', '')
    pbr = m.get('pbrMetallicRoughness', {})
    fac = pbr.get('baseColorFactor', [1.0, 1.0, 1.0, 1.0])
    rgb = np.array(fac[:3], dtype=np.float64)
    bct = pbr.get('baseColorTexture')
    if bct is not None:
        t_idx = bct['index']
        if t_idx not in tex_cache:
            tex = gltf['textures'][t_idx]
            img_info = gltf['images'][tex['source']]
            if 'bufferView' in img_info:
                bv = gltf['bufferViews'][img_info['bufferView']]
                off = bv.get('byteOffset', 0)
                img_bytes = bin_buf[off:off + bv['byteLength']]
                im = Image.open(io.BytesIO(img_bytes)).convert('RGB').resize((32, 32))
                arr = np.asarray(im, dtype=np.float64) / 255.0
                tex_cache[t_idx] = arr.mean(axis=(0, 1))
            else:
                tex_cache[t_idx] = np.array([0.8, 0.8, 0.8])
        tex_srgb = tex_cache[t_idx]
        fac_srgb = np.power(np.clip(rgb, 0.0, 1.0), 1.0 / 2.2)
        out = tex_srgb * fac_srgb
    else:
        out = np.power(np.clip(rgb, 0.0, 1.0), 1.0 / 2.2)
    return tuple(float(np.clip(c, 0.03, 0.96)) for c in out), mname

def load_glb_triangles(glb_path: Path, exclude_patterns=(), max_tris=90000):
    data = glb_path.read_bytes()
    j_len, _ = struct.unpack_from('<I4s', data, 12)
    gltf = json.loads(data[20:20 + j_len].decode('utf-8'))
    b_off = 20 + j_len
    b_len, _ = struct.unpack_from('<I4s', data, b_off)
    bin_buf = memoryview(data)[b_off + 8:b_off + 8 + b_len]

    nodes = gltf.get('nodes', [])
    world_mats = [None] * len(nodes)
    parent = {}
    for idx, nd in enumerate(nodes):
        for ch in nd.get('children', []):
            parent[ch] = idx

    def get_world(idx):
        if world_mats[idx] is not None:
            return world_mats[idx]
        nd = nodes[idx]
        if 'matrix' in nd:
            local = np.array(nd['matrix'], dtype=np.float64).reshape(4, 4).T
        else:
            local = mat4_trs(nd.get('translation', (0,0,0)), nd.get('rotation', (0,0,0,1)), nd.get('scale', (1,1,1)))
        if idx in parent:
            world_mats[idx] = get_world(parent[idx]) @ local
        else:
            world_mats[idx] = local
        return world_mats[idx]

    tex_cache = {}
    tri_pos_list = []
    tri_col_list = []
    tri_mat_list = []

    for n_idx, nd in enumerate(nodes):
        if 'mesh' not in nd:
            continue
        mesh = gltf['meshes'][nd['mesh']]
        m_name = (mesh.get('name', '') + ' ' + nd.get('name', '')).strip()
        if any(pat in m_name for pat in exclude_patterns):
            continue
        W = get_world(n_idx)
        for prim in mesh.get('primitives', []):
            if prim.get('mode', 4) != 4:
                continue
            pos = read_accessor(gltf, bin_buf, prim['attributes']['POSITION']).astype(np.float64)
            if 'indices' in prim:
                idx_arr = read_accessor(gltf, bin_buf, prim['indices']).astype(np.int64).ravel()
                idx_arr = idx_arr[:(len(idx_arr) // 3) * 3]
                tris = pos[idx_arr].reshape(-1, 3, 3)
            else:
                n3 = (len(pos) // 3) * 3
                tris = pos[:n3].reshape(-1, 3, 3)
            if len(tris) == 0:
                continue
            ones = np.ones((tris.shape[0], 3, 1), dtype=np.float64)
            hom = np.concatenate([tris, ones], axis=2)
            t_world = np.einsum('ij,nkj->nki', W, hom)[:, :, :3]
            rgb, mat_name = material_rgb_and_name(gltf, bin_buf, prim.get('material'), tex_cache)
            mid = classify_material(mat_name, m_name, rgb)
            if ('爬山虎' in m_name or 'iv' in m_name.lower()) and len(t_world) > 3000:
                step = max(1, len(t_world) // 1800)
                t_world = t_world[::step]
            tri_pos_list.append(t_world.astype(np.float32))
            cols = np.empty((len(t_world), 3), dtype=np.float32)
            cols[:] = rgb
            tri_col_list.append(cols)
            mats = np.full(len(t_world), mid, dtype=np.uint8)
            tri_mat_list.append(mats)

    if not tri_pos_list:
        return np.zeros((0, 3, 3), dtype=np.float32), np.zeros((0, 3), dtype=np.float32), np.zeros((0,), dtype=np.uint8)
    all_tris = np.concatenate(tri_pos_list, axis=0)
    all_cols = np.concatenate(tri_col_list, axis=0)
    all_mats = np.concatenate(tri_mat_list, axis=0)
    if len(all_tris) > max_tris:
        v0, v1, v2 = all_tris[:, 0], all_tris[:, 1], all_tris[:, 2]
        areas = np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1)
        keep = np.argpartition(areas, -max_tris)[-max_tris:]
        all_tris = all_tris[keep]
        all_cols = all_cols[keep]
        all_mats = all_mats[keep]
    return all_tris, all_cols, all_mats

# ----------------------------------------------------------------------
# 2. 经卫星图与全景平面图校准后的 31 组全校建筑替换映射表
# ----------------------------------------------------------------------
REPLACEMENTS = [
    dict(label='图书馆（含正厅与合院）', glb='01_图书馆/图书馆.glb',
         replace_ids=['LIB_01','LIB_02','LIB_03'], anchor_ids=['LIB_01','LIB_02','LIB_03'],
         yaw_off=180, fit='match_box', exclude=('08 侧墙爬山虎','08 正面爬山虎','展示灯光'), max_tris=38000),
    dict(label='人文学部（LIB_04）', glb='11_人文楼/人文楼.glb',
         replace_ids=['LIB_04'], anchor_ids=['LIB_04'],
         yaw_off=0, fit='match_box', exclude=('展示灯光','远景'), max_tris=20000),
    dict(label='教学楼 1–5 区（228m 完整五段）', glb='20_教学楼1至5区/教学楼1至5区.glb',
         replace_ids=['TEACH1_01','TEACH2_01','TEACH3_01','TEACH4_01','TEACH5_01','CONN_T_01','CONN_T_02','CONN_T_03','CONN_T_04'],
         anchor_ids=['TEACH1_01','TEACH2_01','TEACH3_01','TEACH4_01','TEACH5_01'],
         yaw_off=0, fit='match_box', exclude=('04 北侧邻楼背景','远景'), max_tris=36000),
    dict(label='笃志楼（三翼合院）', glb='02_笃志楼/笃志楼.glb',
         replace_ids=['DUSHI_01','DUSHI_02','DUSHI_03'], anchor_ids=['DUSHI_01','DUSHI_02','DUSHI_03'],
         yaw_off=0, fit='match_box', exclude=('展示灯光',), max_tris=24000),
    dict(label='博学楼（弧形门厅）', glb='03_博学楼/博学楼.glb',
         replace_ids=['BOXUE_01'], anchor_ids=['BOXUE_01'],
         yaw_off=117, fit='uniform_h', exclude=('展示灯光',), max_tris=22000),
    dict(label='艺术楼（双翼玻璃连廊）', glb='04_艺术楼/艺术楼.glb',
         replace_ids=['ART_02','ART_03','ART_04','ART_05','ART_06'], anchor_ids=['ART_03','ART_02','ART_04','ART_05','ART_06'],
         yaw_off=0, fit='match_box', exclude=('展示灯光',), max_tris=22000),
    dict(label='体育馆（高侧窗主馆）', glb='05_体育馆/体育馆.glb',
         replace_ids=['GYM_01','GYM_02'], anchor_ids=['GYM_01','GYM_02'],
         yaw_off=90, fit='match_box', exclude=('展示灯光',), max_tris=18000),
    dict(label='工程实训楼（机电学部）', glb='06_工程实训楼/工程实训楼.glb',
         replace_ids=['LAB_01','LAB_02','LAB_03','LAB_04'], anchor_ids=['LAB_02','LAB_01','LAB_03','LAB_04'],
         yaw_off=180, fit='match_box', exclude=('展示灯光',), max_tris=24000),
    dict(label='工程实训楼（信息学部）', glb='21_工程实训楼_信息学部/工程实训楼_信息学部.glb',
         replace_ids=['LAB_05','LAB_06'], anchor_ids=['LAB_06'],
         yaw_off=0, fit='match_box', exclude=('远景',), max_tris=14000),
    dict(label='行政楼（湖畔主长翼）', glb='07_行政楼/行政楼.glb',
         replace_ids=['ADMIN_01'], anchor_ids=['ADMIN_01'],
         yaw_off=0, fit='match_box', exclude=('展示灯光',), max_tris=24000),
    dict(label='本立楼（外语学部）', glb='16_本立楼/本立楼.glb',
         replace_ids=['BENLI_01'], anchor_ids=['BENLI_01'],
         yaw_off=180, fit='match_box', exclude=('远景',), max_tris=14000),
    dict(label='道生楼（城建学部）', glb='17_道生楼/道生楼.glb',
         replace_ids=['DAOSHENG_01'], anchor_ids=['DAOSHENG_01'],
         yaw_off=180, fit='match_box', exclude=('远景',), max_tris=18000),
    dict(label='学术交流中心（启林研究院）', glb='18_学术交流中心/学术交流中心.glb',
         replace_ids=['EXCHANGE_01','EXCHANGE_02','EXCHANGE_03','EXCHANGE_04'], anchor_ids=['EXCHANGE_01','EXCHANGE_02','EXCHANGE_03','EXCHANGE_04'],
         yaw_off=0, fit='match_box', exclude=('远景',), max_tris=10000),
    dict(label='风雨操场', glb='10_风雨操场/风雨操场.glb',
         replace_ids=['INDOOR_01'], anchor_ids=['INDOOR_01'],
         yaw_off=90, fit='match_box', exclude=('展示灯光',), max_tris=14000),
    dict(label='创新创业基地', glb='19_创新创业基地/创新创业基地.glb',
         replace_ids=['STARTUP_01'], anchor_ids=['STARTUP_01'],
         yaw_off=180, fit='match_box', exclude=('远景',), max_tris=14000),
    dict(label='学术报告厅', glb='13_学术报告厅/学术报告厅.glb',
         replace_ids=['HALL_01'], anchor_ids=['HALL_01'],
         yaw_off=0, fit='match_box', exclude=('展示灯光',), max_tris=14000),
    dict(label='文景园食堂', glb='23_文景园食堂/文景园食堂.glb',
         replace_ids=['WENJING_01','WENJING_02'], anchor_ids=['WENJING_01'],
         yaw_off=-90, fit='match_box', exclude=('远景',), max_tris=12000),
    dict(label='综合楼与文新园食堂', glb='12_综合楼与文新园/综合楼与文新园.glb',
         replace_ids=['WENXIN_01','WENXIN_02','WENXIN_03'], anchor_ids=['WENXIN_01','WENXIN_02','WENXIN_03'],
         yaw_off=-90, fit='match_box', exclude=('展示灯光',), max_tris=16000),
    dict(label='北门（火车涵洞）', glb='08_北门/北门.glb',
         replace_ids=['NORTH_01'], anchor_ids=['NORTH_01'],
         yaw_off=180, fit='fixed_1', exclude=('展示灯光',), max_tris=18000),
    dict(label='西南门', glb='09_西南门/西南门.glb',
         replace_ids=['SOUTHWEST_01'], anchor_ids=['SOUTHWEST_01'],
         yaw_off=0, fit='fixed_1', exclude=('展示灯光',), max_tris=10000),
    dict(label='东南门（光谷一路南门）', glb='22_南门/南门.glb',
         replace_ids=['SOUTH_01'], anchor_ids=['SOUTH_01'],
         yaw_off=0, fit='fixed_1', clip_x=24.0, exclude=('03 校门内侧背景','剪影','远景'), max_tris=12000, y_shift=-3.8),
    dict(label='学生公寓 6 栋（西区浅灰）', glb='30_学生公寓西区_4至7栋/学生公寓西区_4至7栋.glb',
         replace_ids=['D6_01'], anchor_ids=['D6_01'],
         yaw_off=0, fit='match_box', exclude=('02 工字形横向连廊','剪影'), max_tris=11000),
    dict(label='学生公寓 5 栋（西区浅灰）', glb='30_学生公寓西区_4至7栋/学生公寓西区_4至7栋.glb',
         replace_ids=['D5_01'], anchor_ids=['D5_01'],
         yaw_off=0, fit='match_box', exclude=('02 工字形横向连廊','剪影'), max_tris=10000),
    dict(label='学生公寓 4 栋（西区浅灰）', glb='30_学生公寓西区_4至7栋/学生公寓西区_4至7栋.glb',
         replace_ids=['D4_01'], anchor_ids=['D4_01'],
         yaw_off=0, fit='match_box', exclude=('02 工字形横向连廊','剪影'), max_tris=10000),
    dict(label='学生公寓 2–3 栋（北区浅灰）', glb='30_学生公寓西区_4至7栋/学生公寓西区_4至7栋.glb',
         replace_ids=['D2_01','D3_01'], anchor_ids=['D2_01','D3_01'],
         yaw_off=0, fit='match_box', exclude=('02 工字形横向连廊','剪影'), max_tris=10000),
    dict(label='学生公寓东北坡地（坡顶组团）', glb='31_学生公寓东北坡地_1至3栋/学生公寓东北坡地_1至3栋.glb',
         replace_ids=['D9_01','D9_02','D9_03'], anchor_ids=['D9_02','D9_01','D9_03'],
         yaw_off=0, fit='match_box', exclude=('远景',), max_tris=12000),
    dict(label='学生公寓 10 栋（东区北排）', glb='15_学生公寓12栋/学生公寓12栋.glb',
         replace_ids=['D10_01'], anchor_ids=['D10_01'],
         yaw_off=0, fit='match_box', exclude=('展示灯光',), max_tris=12000),
    dict(label='学生公寓 11 栋（东区庭院）', glb='32_学生公寓东区庭院_8至13栋/学生公寓东区庭院_8至13栋.glb',
         replace_ids=['D11_01','D11_02','D11_03'], anchor_ids=['D11_01','D11_02','D11_03'],
         yaw_off=0, fit='match_box', exclude=('远景',), max_tris=12000),
    dict(label='学生公寓 12 栋（东区红砖）', glb='15_学生公寓12栋/学生公寓12栋.glb',
         replace_ids=['D12_01','D12_02','D12_03'], anchor_ids=['D12_01','D12_02','D12_03'],
         yaw_off=0, fit='match_box', exclude=('展示灯光',), max_tris=14000),
    dict(label='学生公寓 13 栋（14层高层）', glb='32_学生公寓东区庭院_8至13栋/学生公寓东区庭院_8至13栋.glb',
         replace_ids=['D13_01','D13_02'], anchor_ids=['D13_01'],
         yaw_off=0, fit='match_box', exclude=('02 东西围合','远景'), max_tris=10000),
    dict(label='学生公寓 15 栋（东区高层）', glb='15_学生公寓12栋/学生公寓12栋.glb',
         replace_ids=['D15_01','D15_02','D15_03'], anchor_ids=['D15_02','D15_01','D15_03'],
         yaw_off=0, fit='match_box', exclude=('展示灯光',), max_tris=12000),
]

def compute_anchor_frame(by_id, anchor_ids, y_shift=0.0):
    b0 = by_id[anchor_ids[0]]
    rot_deg = b0['rotation_deg']
    a = -rot_deg * math.pi / 180.0
    ca, sa = math.cos(a), math.sin(a)
    ox, oz = b0['xy'][0], -b0['xy'][1]
    us, vs, ys, hs = [], [], [], []
    for bid in anchor_ids:
        b = by_id[bid]
        cx, cz = b['xy'][0], -b['xy'][1]
        ab = -b['rotation_deg'] * math.pi / 180.0
        cb, sb = math.cos(ab), math.sin(ab)
        hw, hd = b['size_wh'][0] / 2.0, b['size_wh'][1] / 2.0
        for su in (-1, 1):
            for sv in (-1, 1):
                wx = cx + cb * su * hw - sb * sv * hd
                wz = cz + sb * su * hw + cb * sv * hd
                dx, dz = wx - ox, wz - oz
                us.append(dx * ca + dz * sa)
                vs.append(-dx * sa + dz * ca)
        ys.append(b['ground_z'])
        hs.append(b['height'])
    cu = (min(us) + max(us)) / 2.0
    cv = (min(vs) + max(vs)) / 2.0
    w_span = max(us) - min(us)
    d_span = max(vs) - min(vs)
    world_cx = ox + ca * cu - sa * cv
    world_cz = oz + sa * cu + ca * cv
    base_y = min(ys) + y_shift
    target_h = max(hs)
    return dict(cx=world_cx, cz=world_cz, base_y=base_y, a=a, rot_deg=rot_deg,
                w=w_span, d=d_span, h=target_h, owner_id=anchor_ids[0])

def build_pack():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)

    v47_txt = V47_SRC.read_text(encoding='utf-8', errors='ignore')
    m = re.search(r'<script id="geometry" type="application/octet-stream">([^<]+)</script>', v47_txt)
    raw = gzip.decompress(base64.b64decode(m.group(1)))
    hsz = int.from_bytes(raw[:4], 'little')
    wd = json.loads(raw[4:4 + hsz].decode('utf-8'))
    by_id = {b['id']: b for b in wd['buildings']}

    glb_cache = {}
    meta_records = []
    bin_chunks = []
    all_replaced_ids = set()
    total_tris = 0
    mat_hist = np.zeros(16, dtype=np.int64)

    for spec in REPLACEMENTS:
        glb_fp = MAIN_DIR / spec['glb']
        assert glb_fp.is_file(), f'Missing GLB: {glb_fp}'
        cache_key = (str(glb_fp), tuple(spec.get('exclude', ())), spec.get('max_tris', 60000))
        if cache_key not in glb_cache:
            glb_cache[cache_key] = load_glb_triangles(glb_fp, spec.get('exclude', ()), spec.get('max_tris', 60000))
        tris_local, cols, mats = glb_cache[cache_key]
        if len(tris_local) == 0:
            continue

        if spec.get('clip_x'):
            lim = float(spec['clip_x'])
            c_tri_x = tris_local[:, :, 0].mean(axis=1)
            keep_c = np.abs(c_tri_x) <= lim
            tris_local = tris_local[keep_c]
            cols = cols[keep_c]
            mats = mats[keep_c]

        frame = compute_anchor_frame(by_id, spec['anchor_ids'], spec.get('y_shift', 0.0))

        pts = tris_local.reshape(-1, 3)
        mn = pts.min(axis=0); mx = pts.max(axis=0)
        ctr_x = (mn[0] + mx[0]) * 0.5
        ctr_z = (mn[2] + mx[2]) * 0.5
        min_y = mn[1]

        ya = math.radians(spec.get('yaw_off', 0.0))
        cy, sy = math.cos(ya), math.sin(ya)
        lx = pts[:, 0] - ctr_x
        ly = pts[:, 1] - min_y
        lz = pts[:, 2] - ctr_z
        rx = lx * cy + lz * sy
        rz = -lx * sy + lz * cy
        rx_span = max(0.5, float(rx.max() - rx.min()))
        rz_span = max(0.5, float(rz.max() - rz.min()))
        ry_span = max(0.5, float(ly.max() - ly.min()))

        fit = spec.get('fit', 'match_box')
        if fit == 'fixed_1':
            scale_x = scale_y = scale_z = 1.0
        elif fit == 'uniform_w':
            s = frame['w'] / rx_span
            s_xz = min(s, 1.35)
            s_y = min(s_xz, (frame['h'] * 1.15) / ry_span)
            scale_x, scale_y, scale_z = s_xz, s_y, s_xz
        elif fit == 'uniform_h':
            s = frame['h'] / ry_span
            scale_x, scale_y, scale_z = s, s, s
        else:
            sx = frame['w'] / rx_span
            sz = frame['d'] / rz_span
            sy_s = frame['h'] / ry_span
            mid = math.sqrt(sx * sz)
            scale_x = max(mid / 1.35, min(mid * 1.35, sx))
            scale_z = max(mid / 1.35, min(mid * 1.35, sz))
            scale_y = max(0.75, min(1.18, sy_s))

        u = rx * scale_x
        v = rz * scale_z
        wy = ly * scale_y + frame['base_y'] - 0.18
        ca, sa = math.cos(frame['a']), math.sin(frame['a'])
        wx = frame['cx'] + ca * u - sa * v
        wz = frame['cz'] + sa * u + ca * v

        w_tris = np.stack([wx, wy, wz], axis=1).reshape(-1, 3, 3).astype(np.float32)

        e1 = w_tris[:, 1] - w_tris[:, 0]
        e2 = w_tris[:, 2] - w_tris[:, 0]
        ns_raw = np.cross(e1, e2)
        nlen = np.linalg.norm(ns_raw, axis=1, keepdims=True)
        valid = (nlen[:, 0] > 1e-8)
        w_tris = w_tris[valid]
        cols_v = cols[valid]
        mats_v = mats[valid]
        ns_area = ns_raw[valid]
        ns = ns_area / nlen[valid]

        # 折痕角平滑顶点法线（40° 以内自动平滑过渡，让圆柱/拱廊/穹顶丝滑，90° 建筑硬角保持锐利！）
        n_tris = len(w_tris)
        v_norms = np.repeat(ns[:, None, :], 3, axis=1).astype(np.float32)
        qkeys = np.round(w_tris * 100.0).astype(np.int32)
        bucket = {}
        for ti in range(n_tris):
            mid_i = int(mats_v[ti])
            for vi in range(3):
                key = (int(qkeys[ti, vi, 0]), int(qkeys[ti, vi, 1]), int(qkeys[ti, vi, 2]), mid_i)
                lst = bucket.get(key)
                if lst is None:
                    bucket[key] = [(ti, vi)]
                else:
                    lst.append((ti, vi))
        COS_CREASE = 0.766  # cos(40 deg)
        for lst in bucket.values():
            if len(lst) < 2:
                continue
            for ti, vi in lst:
                n0 = ns[ti]
                acc = ns_area[ti].copy()
                for tj, _ in lst:
                    if tj != ti and float(np.dot(n0, ns[tj])) >= COS_CREASE:
                        acc += ns_area[tj]
                al = float(np.linalg.norm(acc))
                if al > 1e-8:
                    v_norms[ti, vi] = acc / al

        # 统计材质分类直方图
        for mid_k in range(1, 11):
            mat_hist[mid_k] += int(np.sum(mats_v == mid_k))

        # 打包格式 V3（每三角面 31 字节）：rel_q(N*18B) + vn_q(N*9B平滑顶点法线) + c_q(N*3B) + m_q(N*1B)
        w_flat = w_tris.reshape(-1, 3)
        w_min = w_flat.min(axis=0); w_max = w_flat.max(axis=0)
        w_ctr = (w_min + w_max) * 0.5
        rel_q = np.clip(np.round((w_tris - w_ctr) * 64.0), -32767, 32767).astype('<i2')
        n_q   = np.clip(np.round(v_norms * 127.0), -127, 127).astype(np.int8)
        c_q   = np.clip(np.round(cols_v * 255.0), 0, 255).astype(np.uint8)
        m_q   = mats_v.astype(np.uint8)

        chunk = rel_q.tobytes() + n_q.tobytes() + c_q.tobytes() + m_q.tobytes()
        bin_chunks.append(chunk)

        fx_dir = ca * sy - sa * cy
        fz_dir = sa * sy + ca * cy
        dist_view = max(28.0, float(max(w_max[0]-w_min[0], w_max[2]-w_min[2])) * 0.62)
        tp_x = float(w_ctr[0] + fx_dir * dist_view)
        tp_z = float(w_ctr[2] + fz_dir * dist_view)
        tp_yaw = float(math.atan2(w_ctr[0] - tp_x, w_ctr[2] - tp_z))

        meta_records.append(dict(
            label=spec['label'],
            owner=frame['owner_id'],
            replaced=spec['replace_ids'],
            tris=int(len(w_tris)),
            ctr=[round(float(w_ctr[0]), 2), round(float(w_ctr[1]), 2), round(float(w_ctr[2]), 2)],
            baseY=round(float(frame['base_y']), 2),
            r=round(float(np.linalg.norm(w_max - w_min) * 0.52 + 3.0), 2),
            tp=[round(tp_x, 1), round(tp_z, 1), round(tp_yaw, 3)],
            bytes=len(chunk)
        ))
        all_replaced_ids.update(spec['replace_ids'])
        total_tris += len(w_tris)

    header = dict(
        version='test-v3-nextgen',
        stride_bytes=31,
        total_tris=total_tris,
        replaced_ids=sorted(all_replaced_ids),
        models=meta_records
    )
    h_bytes = json.dumps(header, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    raw_pack = struct.pack('<I', len(h_bytes)) + h_bytes + b''.join(bin_chunks)
    gz_pack = gzip.compress(raw_pack, compresslevel=6)
    pack_hash = hashlib.sha256(gz_pack).hexdigest()[:8]
    pack_name = f'new_models_{pack_hash}.bin.gz'
    for old_f in ASSETS.glob('new_models*.bin.gz'):
        try: old_f.unlink()
        except Exception: pass
    (ASSETS / pack_name).write_bytes(gz_pack)
    header['pack_file'] = pack_name
    header['pack_hash'] = pack_hash
    (ASSETS / 'manifest.json').write_text(json.dumps(header, ensure_ascii=False, indent=2), encoding='utf-8')
    names = {1:'红砖',2:'石材/粉刷',3:'玻璃幕墙',4:'金属铝框',5:'金铜铭牌',6:'瓦片屋顶',7:'彩漆饰带',8:'植被红枫',9:'实木',10:'花岗岩'}
    print('Material distribution:', ' | '.join(f'{names[k]}:{mat_hist[k]:,}' for k in range(1,11) if mat_hist[k]))
    print(f'PACKED V2 {len(meta_records)} models ({len(all_replaced_ids)} old blocks) | total_tris={total_tris:,} | gz={len(gz_pack)/1e6:.2f}MB | file={pack_name}')

    shutil.copy2(V47_SRC, OUT_DIR / 'v47.html')
    patch_test_html(v47_txt, header)

# ----------------------------------------------------------------------
# 3. 注入 V2 分材质 PBR 着色器 + 鼠标操控 + 视线飞行背包
# ----------------------------------------------------------------------
V2_SHADER_HELPER = r"""
uniform float v2PBR;
in float vMat;

// 极速零循环平滑噪声（专为 Windows ANGLE/FXC 秒级编译优化，绝不卡死）
float v2h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float v2n(vec2 p){
  vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(v2h(i),v2h(i+vec2(1.,0.)),f.x),mix(v2h(i+vec2(0.,1.)),v2h(i+vec2(1.,1.)),f.x),f.y);
}
float v2n2(vec2 p){return v2n(p)*.65+v2n(p*2.13+vec2(13.7,7.9))*.35;}

// 5点旋转软阴影（单次调用、编译极快、软边抗锯齿）
float softOcc5(vec3 Nn){
  if(min(S.x,S.y)<0.||max(S.x,S.y)>1.)return 1.;
  float d=S.z-.00014-.00026*(1.-max(dot(Nn,sun),0.));
  if(fastShadow>.5)return texture(depth,vec3(S.xy,d));
  vec2 t=1.45/vec2(textureSize(depth,0));
  float a=v2h(floor(gl_FragCoord.xy))*6.28318;
  vec2 u=vec2(cos(a),sin(a))*t, v=vec2(-u.y,u.x);
  return (texture(depth,vec3(S.xy,d))
    +texture(depth,vec3(S.xy+u,d))+texture(depth,vec3(S.xy-u,d))
    +texture(depth,vec3(S.xy+v,d))+texture(depth,vec3(S.xy-v,d)))*.2;
}
// 单次天空环境反射采样（晴空/云层/黄昏/夜景/太阳圆盘）
vec3 envSkyFast(vec3 R){
  float up=clamp(R.y,-.12,1.);
  vec3 hor=mix(vec3(.88,.93,.98),vec3(1.,.74,.48),twilight);
  vec3 zen=mix(vec3(.22,.52,.88),vec3(.24,.28,.56),twilight);
  vec3 sky=mix(hor,zen,smoothstep(-.04,.58,up));
  vec2 q=R.xz/max(R.y+.14,.16)*1.1+clock*.005;
  float cl=smoothstep(.48,.76,v2n2(q))*smoothstep(.05,.24,up);
  sky=mix(sky,mix(vec3(1.,.98,.94),vec3(1.,.85,.66),twilight),cl*.75);
  vec3 env=mix(mix(vec3(.28,.31,.28),vec3(.11,.12,.17),night),sky,smoothstep(-.10,.08,R.y));
  float sp=max(dot(R,sun),0.);
  env+=mix(vec3(1.,.94,.82),vec3(1.,.68,.36),twilight)*(pow(sp,38.)*.5+pow(sp,220.)*2.1)*(1.-night)*(1.-overcast*.8);
  env=mix(env,mix(vec3(.28,.33,.40),vec3(.46,.51,.58),smoothstep(0.,.5,up)),overcast*.70);
  return mix(env,mix(vec3(.10,.14,.25),vec3(.02,.04,.11),smoothstep(0.,.6,up)),night);
}
// 精简 GGX 高光
float ggxFast(vec3 Nn,vec3 V,vec3 L,float r){
  vec3 H=normalize(V+L);
  float nh=max(dot(Nn,H),0.), a=max(r*r,.014), a2=a*a;
  float d=nh*nh*(a2-1.)+1.;
  return clamp(a2/(3.14159*d*d+1e-4)*.25,0.,6.);
}
vec3 acesTone(vec3 x){x*=1.05;return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);}

// V2 极速分材质 PBR 主函数（统一单出口，零分支编译爆炸！）
vec3 renderV2PBR(vec3 baseAlb,float edgeFactor){
  vec3 Nn=normalize(N);
  vec3 V=normalize(eye-P);
  vec3 dir=-V;
  float dist=length(eye-P);
  int m=int(floor(vMat+.5));

  // 三平面局部切空间
  vec3 T=abs(Nn.y)>.68?vec3(1.,0.,0.):abs(Nn.x)>abs(Nn.z)?vec3(0.,0.,sign(Nn.x)):vec3(sign(Nn.z),0.,0.);
  vec3 B=abs(Nn.y)>.68?vec3(0.,0.,1.):vec3(0.,1.,0.);
  vec2 uv=abs(Nn.y)>.68?P.xz:abs(Nn.x)>abs(Nn.z)?vec2(P.z,P.y):vec2(P.x,P.y);

  vec3 alb=baseAlb;
  float rough=.78, metal=0., ao=1., isGlass=0.;
  vec3 emit=vec3(0.);
  float df=1.-smoothstep(18.,95.,dist);
  float gn=v2n2(uv*3.4);

  if(m==1){
    // 1. 红砖/陶土砖：错缝砖纹 + 灰白砂浆凹缝法线
    vec2 buv=uv/vec2(.28,.078); buv.x+=mod(floor(buv.y),2.)*.5;
    vec2 f=fract(buv);
    float bm=mix(1.,smoothstep(.045,.10,f.x)*smoothstep(.045,.10,1.-f.x)*smoothstep(.075,.16,f.y)*smoothstep(.075,.16,1.-f.y),df);
    vec3 bc=alb*(.85+.22*v2h(floor(buv))+(.12*gn-.06));
    alb=mix(mix(alb*.52+vec3(.31,.28,.25),vec3(.68,.65,.60),.45),bc,bm);
    float gx=(smoothstep(.02,.10,f.x)-smoothstep(.02,.10,1.-f.x))*.30*df;
    float gy=(smoothstep(.04,.16,f.y)-smoothstep(.04,.16,1.-f.y))*.34*df;
    Nn=normalize(Nn+T*gx+B*gy);
    rough=mix(.92,.78,bm); ao*=mix(.84,1.,bm);
  }else if(m==2){
    // 2. 干挂石材/灰瓷砖/粉刷墙
    vec2 suv=uv/vec2(1.25,.65), sf=fract(suv);
    float sm=smoothstep(.018,.045,sf.x)*smoothstep(.018,.045,1.-sf.x)*smoothstep(.024,.055,sf.y)*smoothstep(.024,.055,1.-sf.y);
    alb=alb*(.94+(v2h(floor(suv))-.5)*.07+(.10*gn-.05))*mix(.80,1.,mix(1.,sm,df));
    Nn=normalize(Nn+(T+B)*((gn-.5)*.06*df));
    rough=.68+.14*gn;
    ao*=mix(.86,1.,smoothstep(0.,2.2,P.y-facade.z));
  }else if(m==3){
    // 3. 建筑幕墙玻璃（标记给下方统一环境反射处理）
    isGlass=1.;
    Nn=normalize(Nn+T*(sin(uv.x*1.45+uv.y*.6)*.015)+B*(cos(uv.y*1.65-uv.x*.5)*.015));
    rough=.065;
    float blind=.85+.15*sin(P.y*14.);
    vec2 wc=floor(vec2((P.x+P.z)*.28,P.y*.29));
    float lit=step(.54,v2h(wc))*max(night*.95,twilight*.48);
    alb=mix(mix(alb*.26,vec3(.06,.11,.15),.55)*blind,vec3(1.,.76,.40),lit);
    emit=vec3(1.,.76,.40)*lit*.65;
  }else if(m==4){
    // 4. 铝型材/钢构/栏杆
    alb*=(.92+.14*gn); rough=.28+.08*gn; metal=.74;
  }else if(m==5){
    // 5. 鎏金字/青铜/红铭牌
    rough=.24; metal=.82;
    if(alb.r>.75&&alb.g>.55)emit=alb*(.22+.55*night);
  }else if(m==6){
    // 6. 坡屋顶瓦片/屋面
    float rib=sin(uv.x*22.);
    alb*=(.90+.12*rib*df+(.06*gn-.03));
    Nn=normalize(Nn+T*(cos(uv.x*22.)*.24*df));
    rough=.84;
  }else if(m==7){
    // 7. 明黄饰带/建筑彩漆
    alb*=(.95+.08*gn); rough=.44;
  }else if(m==8){
    // 8. 红枫/爬山虎/绿植
    alb*=(.80+.40*gn); rough=.76;
    emit+=alb*vec3(1.15,.65,.28)*pow(clamp(dot(dir,sun),0.,1.),3.)*(1.-night)*.42;
  }else if(m==9){
    // 9. 实木
    alb*=(.86+.26*v2n(vec2(uv.x*2.,uv.y*12.))); rough=.56;
  }else if(m==10){
    // 10. 抛光黑花岗岩
    alb*=(.90+.18*gn); rough=.16; metal=.18;
  }else{
    // 0. 校园地形/道路/球场/林木 V2 质感增强
    if(layer==1.){
      float g1=v2n2(P.xz*.08);
      alb=mix(alb*vec3(.78,.84,.72),alb*vec3(1.14,1.10,.88),g1)*(.92+.16*gn);
      rough=.90;
    }else if(layer==2.){
      alb*=(.84+.32*gn);
      float sss=pow(clamp(dot(dir,sun),0.,1.),3.)*(1.-night);
      emit+=alb*(alb.r>alb.g*1.3?vec3(1.2,.56,.20)*.46:vec3(.55,.85,.35)*.20)*sss;
      rough=.78;
    }else if(layer==3.&&N.y>.85){
      alb*=(.88+.22*gn); rough=.58;
    }else if(abs(N.y)<.2){
      alb*=(.92+.16*gn); rough=.74;
    }
  }

  // 湖面动态双层波纹标记
  bool isWater=(m==0&&N.y>.9&&P.y<-.34&&P.y>-.42&&(distance(C,vec3(84.,125.,64.)/255.)<.008||distance(C,vec3(34.,62.,76.)/255.)<.008));
  float wr1=0.;
  if(isWater){
    wr1=sin(P.z*2.1+clock*1.4+sin(P.x*.45+clock*.5));
    float wr2=cos(P.x*2.7-P.z*.9+clock*1.1);
    Nn=normalize(vec3(.042*wr2,1.,.042*wr1));
    rough=.05;
  }

  // 冬季积雪
  if(winter>.0&&((m==6)||(N.y>.55&&P.y>facade.z+facade.w-.6&&facade.w>0.)||layer==1.)){
    float cov=smoothstep(.26,.72,Nn.y)*(.90+.10*gn);
    alb=mix(alb,vec3(.93,.96,1.),cov); rough=mix(rough,.42,cov); metal*=(1.-cov);
  }

  // 全局单次软阴影 + 单次环境天空反射 + PBR 光照合成
  float NdL=max(dot(Nn,sun),0.);
  float NdV=max(dot(Nn,V),0.01);
  float vis=softOcc5(Nn);
  float shTerm=mix(vis,.70,overcast*.82);
  ao*=mix(.65,1.,smoothstep(-.55,.35,Nn.y));

  vec3 skyAmb=mix(mix(vec3(.52,.66,.86),vec3(.62,.52,.66),twilight),vec3(.16,.22,.42),night);
  vec3 gndAmb=mix(mix(vec3(.38,.35,.30),vec3(.34,.24,.18),twilight),vec3(.07,.08,.13),night);
  vec3 hemi=mix(gndAmb,skyAmb,Nn.y*.5+.5)*ao;
  vec3 sunCol=mix(vec3(1.22,1.14,1.02),vec3(1.45,.82,.42),twilight)*(1.-.78*night-.32*overcast);

  vec3 envRef=envSkyFast(reflect(dir,Nn));
  vec3 col;
  if(isGlass>.5){
    float Fg=mix(.10,.94,pow(1.-NdV,3.6));
    col=mix(alb,envRef,Fg)+sunCol*ggxFast(Nn,V,sun,.065)*vis*(1.-night)*(1.-overcast*.75)*.9+emit;
  }else if(isWater){
    float Fw=mix(.08,.92,pow(1.-NdV,4.));
    col=mix(C*mix(.72,.24,night),envRef,Fw)+sunCol*ggxFast(Nn,V,sun,.05)*vis*(1.-night)*.7;
    if(mirrorOn>.5){
      vec4 scr=proj*vec4(P,1.); vec2 st=scr.xy/scr.w*.5+.5; st.y+=wr1*mix(.0045,.0012,winter);
      col=mix(col,texture(mirrored,st).rgb,clamp(.25+.55*Fw,0.,.78));
    }
  }else{
    vec3 F0=mix(vec3(.04),alb,metal);
    vec3 F=F0+(1.-F0)*pow(1.-NdV,5.);
    vec3 kD=(1.-F)*(1.-metal);
    float sp=ggxFast(Nn,V,sun,rough)*NdL*shTerm;
    float envStr=mix(.05,.80,metal)+(1.-rough)*(1.-rough)*.24;
    col=kD*alb*(hemi*.82+sunCol*NdL*shTerm)+F*(sunCol*sp*(.35+.65*(1.-rough))+envRef*envStr*ao)+emit;
  }

  // 北门涵洞、九号车灯与角色脚底软影
  vec2 g2=P.xz-vec2(-114.24,-275.29);
  float tun=dot(g2,vec2(.454,.891)), ln=dot(g2,vec2(-.891,.454));
  if(abs(tun)<11.4&&abs(ln)<10.1&&P.y<5.82)col*=mix(vec3(.42,.42,.40),vec3(1.),smoothstep(2.,11.4,abs(tun)));
  if(headLamp.w>.5){
    vec2 hv=P.xz-headLamp.xy, dL=vec2(sin(headLamp.z),cos(headLamp.z));
    float hz=dot(hv,dL), hdx=abs(dot(hv,vec2(dL.y,-dL.x))), rch=headLamp.w*8.+3.;
    col+=vec3(.78,.68,.42)*smoothstep(.44,1.9,hz)*(1.-smoothstep(rch*.47,rch,hz))*
      (1.-smoothstep(.12+abs(hz)*.12,.31+abs(hz)*.326,hdx))*(1.-smoothstep(.92,2.37,abs(P.y-hero.y)));
  }
  float hsh=length((P.xz-hero.xz+sun.xz*.3)*vec2(1.,1.06));
  if(abs(P.y-hero.y)<.56)col*=.60+.40*smoothstep(.15,1.05,hsh);

  float haze=1.-exp(-max(dist-22.,0.)*(mix(.00095,.00018,smoothstep(65.,310.,eye.y))+overcast*.00095));
  vec3 skyFog=mix(mix(vec3(.76,.85,.95),vec3(.96,.75,.54),twilight),vec3(.09,.13,.25),night);
  col=mix(col*mix(vec3(.31,.19,.16),vec3(1.),edgeFactor),skyFog,haze);
  col+=vec3(.24,.11,.035)*pow(max(0.,dot(normalize(vec3(sun.x,.27,sun.z)),dir)),7.)*twilight;
  if(clay>.5){float gr=.62+.22*NdL*vis+.08*Nn.y;col=mix(vec3(.98,.98,.97)*gr,vec3(.92,.94,.97),haze);}
  return acesTone(col);
}
"""

def patch_test_html(src: str, header: dict):
    out = src
    out = re.sub(r'<title>.*?</title>', '<title>红枫校园模拟器 · UE5 写实测试服（全平台）</title>', out, count=1)

    panel_css = """
#testBar{position:fixed;top:max(8px,env(safe-area-inset-top));left:50%;transform:translateX(-50%);z-index:9999;display:flex;align-items:center;gap:6px;padding:6px 12px;border-radius:999px;background:rgba(14,18,24,.84);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);color:#f4f2eb;font:12px/1.3 "Microsoft YaHei UI",-apple-system,BlinkMacSystemFont,sans-serif;box-shadow:0 8px 28px rgba(0,0,0,.42);border:1px solid rgba(255,255,255,.16);max-width:96vw;flex-wrap:wrap;user-select:none;-webkit-user-select:none}
#testBar b{color:#ff9e64;letter-spacing:.5px;white-space:nowrap}
#testBar button,#testBar select{background:#263038;color:#f4f2eb;border:1px solid rgba(255,255,255,.18);border-radius:14px;padding:4px 9px;font:inherit;cursor:pointer;touch-action:manipulation}
#testBar button.on{background:#b43c2a;border-color:#ff8a6b;color:#fff;font-weight:600}
#testBar button.pbr{background:#18755d;border-color:#53e2bc;color:#fff;font-weight:600}
#testBar button.wx{background:#7d4e1f;border-color:#f2b866;color:#fff;font-weight:600}
#testBar button:hover,#testBar select:hover{background:#3a4854}
#testBar .stat{color:#b7c2c8;font:11px Consolas,monospace;white-space:nowrap}
#testBar #tbFold{display:none}
#testBar.folded #tbFold{display:inline-block}
#testBar.folded > *:not(#tbFold):not(b){display:none!important}
#testBar.folded{padding:4px 10px;gap:5px}
@media (max-width:960px){
  #testBar{padding:4px 8px;gap:4px;font-size:11px;border-radius:18px;max-width:94vw}
  #testBar .desk-only{display:none!important}
  #testBar #tbFold{display:inline-block}
  #testBar select{max-width:128px}
  #testBar .stat{display:none}
}
#aimDot{position:fixed;left:50%;top:50%;width:5px;height:5px;margin:-2.5px 0 0 -2.5px;border-radius:50%;background:rgba(255,255,255,.78);box-shadow:0 0 0 1.5px rgba(0,0,0,.38);pointer-events:none;z-index:9990;display:none}
#lockHint{position:fixed;bottom:max(14px,env(safe-area-inset-bottom));left:50%;transform:translateX(-50%);padding:5px 14px;border-radius:999px;background:rgba(18,22,26,.78);color:#f2efe6;font:12px/1.4 "Microsoft YaHei UI",-apple-system,sans-serif;pointer-events:none;z-index:9990;opacity:0;transition:opacity .4s ease;white-space:nowrap;border:1px solid rgba(255,255,255,.14);max-width:92vw;overflow:hidden;text-overflow:ellipsis}
#lockHint.show{opacity:1}
"""
    out = out.replace('</style>', panel_css + '</style>', 1)

    pack_file = header.get('pack_file', 'new_models.bin.gz')
    pack_hash = header.get('pack_hash', 'v2')
    panel_html = f"""<div id="testBar">
  <b>UE5 测试服 · {pack_hash}</b>
  <button id="tbFold" title="展开/收起顶部测试栏">收起</button>
  <button id="tbPBR" class="pbr" title="实时对比 UE5 写实电影风与 V1 原版平涂">画质：UE5 写实</button>
  <button id="tbWx" class="wx" title="一键切换天气与光影氛围：金秋晴 / 金秋黄昏 / 璀璨夜景 / 盛夏绿荫 / 冬日飞雪">天气：金秋晴</button>
  <button id="tbToggle" class="on" title="实时切换新建模与原版 v47 建筑">新建模：开</button>
  <button id="tbLook" class="on desk-only" title="切换鼠标控制视角模式：锁定360° / 自由悬停 / 原版拖拽">视角：鼠标锁定</button>
  <button id="tbSens" class="desk-only" title="切换鼠标转向灵敏度（低 / 极低 / 中 / 高）">灵敏：低</button>
  <select id="tbTeleport" title="一键传送至新建模建筑前"><option value="">⚡ 传送建筑…</option></select>
  <button id="tbV47" class="desk-only" onclick="window.open('v47.html','_blank')">原版v47 ↗</button>
  <span class="stat" id="tbStat">正在载入 UE5 引擎…</span>
</div>
<div id="aimDot"></div>
<div id="lockHint">移动鼠标看四周 · WASD 移动 · 双击空格穿脱飞行背包（朝视角飞）· Esc/Alt 呼出光标</div>"""
    out = out.replace('</body>', panel_html + '\n</body>', 1)

    # 0. 默认天气改为「晴朗金秋红枫」(season=1 为晴天，0 为黄昏，2 为夜景，5 为冬雪)，配 31° 金秋午后立体暖阳
    out = out.replace('night=0,dusk=0,rain=0,season=5,', 'night=0,dusk=0,rain=0,season=1,', 1)
    out = out.replace('vy=night=rain=dusk=0\n        season=5', 'vy=night=rain=dusk=0\n        season=1', 1)
    out = out.replace('vy=night=rain=dusk=0\r\n        season=5', 'vy=night=rain=dusk=0\r\n        season=1', 1)
    out = out.replace('let sun=norm([-.89,1.03,.41])', 'let sun=norm([-.92,.62,.48])', 1)

    # 1. 全局控制变量
    assert 'let clay = false' in out
    out = out.replace(
        'let clay = false',
        'let clay = false, useNewModels = true, useV2PBR = true, newModelSet = new Set(), lookMode = "lock", mouseSensMul = 0.42, lastLookTime = -99, hoverLast = null, hoverEdgeDir = 0, lastSpaceTap = 0',
        1
    )

    # 2. 扩展顶点属性 location=3 (matId) 与 scene 顶点/片段着色器接入 V3 次世代 PBR
    old_attrs = "const attrs='layout(location=0) in vec3 pos;layout(location=1) in vec3 normal;layout(location=2) in vec3 color;'"
    assert old_attrs in out, 'Anchor attrs not found'
    out = out.replace(
        old_attrs,
        "const attrs='layout(location=0) in vec3 pos;layout(location=1) in vec3 normal;layout(location=2) in vec3 color;layout(location=3) in float aMat;'",
        1
    )
    old_vs = "uniform mat4 light;out vec3 N,P,C,S;\nvoid main(){N=normal;P=move().xyz;C=color;S=(light*vec4(P,1.)).xyz*.5+.5;gl_Position=proj*vec4(P,1.);}`,"
    old_vs_crlf = old_vs.replace('\n', '\r\n')
    target_vs = old_vs_crlf if old_vs_crlf in out else old_vs
    assert target_vs in out, 'Anchor VS not found'
    out = out.replace(
        target_vs,
        "uniform mat4 light;out vec3 N,P,C,S;out float vMat;\nvoid main(){N=normal;P=move().xyz;C=color;vMat=aMat;S=(light*vec4(P,1.)).xyz*.5+.5;gl_Position=proj*vec4(P,1.);}`,",
        1
    )

    # 在 scene FS 中插入 V3_SCENE_SHADER_HELPER 并在 main() 中跳过冗余 occlusion() 且分支路由
    old_fs_head = "uniform float winter,summer,layer,mirrorOn,fastShadow;uniform vec4 headLamp;uniform sampler2D mirrored;uniform mat4 proj;"
    assert old_fs_head in out, 'Anchor FS head not found'
    out = out.replace(old_fs_head, old_fs_head + '\n' + V3_SCENE_SHADER_HELPER, 1)

    old_vis_line = "float l=max(dot(N,sun),0.),vis=occlusion(),dist=length(eye-P);"
    assert old_vis_line in out, 'Anchor vis line not found'
    out = out.replace(old_vis_line, "float l=max(dot(N,sun),0.),vis=v2PBR>.5?1.:occlusion(),dist=length(eye-P);", 1)

    old_fs_branch = "// 屋面、坡檐、草坪依朝上法线承雪，跑道及球场材质不参与。"
    assert old_fs_branch in out, 'Anchor FS branch not found'
    out = out.replace(
        old_fs_branch,
        "if(v2PBR>.5){outC=vec4(renderV2PBR(albedo,edge),1.);return;}\n " + old_fs_branch,
        1
    )

    # 2b. 升级体积云瑞利散射天空 (skyP) 与角色/九号电动车 PBR 着色 (actorP)
    sky_m = re.search(r"const skyP=program\('out vec2 v;void main\(\)\{v=vec2\(\(gl_VertexID<<1\)&2,gl_VertexID&2\)\*2\.-1\.;gl_Position=vec4\(v,0\.,1\.\);\}',`[\s\S]*?`\)", out)
    assert sky_m, 'Anchor skyP not found'
    out = out[:sky_m.start()] + "const skyP=program('out vec2 v;void main(){v=vec2((gl_VertexID<<1)&2,gl_VertexID&2)*2.-1.;gl_Position=vec4(v,0.,1.);}',`" + V3_SKY_FS + "`)" + out[sky_m.end():]

    act_m = re.search(r"in vec3 N,C,W;in vec2 netPos;uniform bool tennisMesh;uniform vec3 eye,sun;uniform float night,indoor,overcast;out vec4 outC;[\s\S]*?outC=vec4\(color,alpha\);\s*\}`\)", out)
    assert act_m, 'Anchor actorP FS not found'
    out = out[:act_m.start()] + V3_ACTOR_FS + "`)" + out[act_m.end():]

    # 2c. 注入 V3 渲染引擎并在 treeBuffer() 中采集全校每一株树用于构建真实蓬松植物树冠
    old_tb_fn = "function treeBuffer(g){"
    assert old_tb_fn in out, 'Anchor treeBuffer not found'
    out = out.replace(old_tb_fn, V3_ENGINE_JS + "\n" + old_tb_fn, 1)

    old_tb_col = "const crownColor=Array.from(a.subarray(j+stride-3,j+stride))"
    assert old_tb_col in out, 'Anchor treeBuffer crownColor not found'
    out = out.replace(
        old_tb_col,
        old_tb_col + "\n  V3.recordTree(x,y0,y1,z,(x1-x0)*.5,(z1-z0)*.5,crownColor);",
        1
    )

    # 2d. 接入 HDR 离屏 FBO、真实植物树冠渲染与 SSAO/Bloom/AgX 电影后处理管线
    old_draw_start = "gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(.17,.22,.25,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)"
    assert old_draw_start in out, 'Anchor draw start not found'
    out = out.replace(
        old_draw_start,
        "V3.beginMainPass();gl.clearColor(.17,.22,.25,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)",
        1
    )
    old_draw_world = "gl.enable(gl.DEPTH_TEST);world(false,V,eye);paintSigns(V,eye)}"
    assert old_draw_world in out, 'Anchor draw world not found'
    out = out.replace(
        old_draw_world,
        "gl.enable(gl.DEPTH_TEST);world(false,V,eye);if(useV2PBR)V3.drawFoliage(V,eye);paintSigns(V,eye)}",
        1
    )
    old_draw_end = "gl.enable(gl.DEPTH_TEST);actors(V,eye);if(room)paintSigns(V,eye);flakes(V,eye);return V"
    assert old_draw_end in out, 'Anchor draw end not found'
    out = out.replace(
        old_draw_end,
        "gl.enable(gl.DEPTH_TEST);actors(V,eye);if(room)paintSigns(V,eye);flakes(V,eye);V3.endPostPass(eye);return V",
        1
    )

    # 3. 阴影贴图与分辨率防爆优化：限制渲染上限避免 2K/高DPI屏拉爆填充率，并节流镜湖 copyTexSubImage2D 防卡顿！
    old_sm = "const next=min(maxShadow,[1024,2048,4096][quality])"
    assert old_sm in out, 'Anchor shadow map size not found'
    out = out.replace(old_sm, "const next=min(maxShadow,[1024,1536,2048][quality])", 1)

    old_ratio = "let ratio=min(devicePixelRatio,[1080,1920,2560][quality]/max(viewW,viewH),2)"
    if old_ratio in out:
        out = out.replace(old_ratio, "let ratio=min(devicePixelRatio,[1080,1440,1680][quality]/max(viewW,viewH),1.35)", 1)

    old_ref_cond = "mirrorOn=!room&&!clay&&canvas.width>=256&&canvas.height>=144&&hypot(eye[0]+65,eye[2]+210)<(quality?216:145)&&eye[1]<135\n if(!mirrorOn)return"
    old_ref_cond_crlf = old_ref_cond.replace('\n', '\r\n')
    target_rc = old_ref_cond_crlf if old_ref_cond_crlf in out else old_ref_cond
    if target_rc in out:
        out = out.replace(
            target_rc,
            "mirrorOn=!room&&!clay&&canvas.width>=256&&canvas.height>=144&&hypot(eye[0]+65,eye[2]+210)<155&&eye[1]<115\n if(!mirrorOn||(frameCount%3)!==0)return",
            1
        )

    # 4. 在原版 VAO 上传时明确关闭 location=3 默认给 0.0
    old_vao_loop = "for(let i=0;i<3;i++){gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,3,gl.FLOAT,false,36,12*i)}"
    assert old_vao_loop in out, 'Anchor old VAO loop not found'
    out = out.replace(
        old_vao_loop,
        old_vao_loop + "gl.disableVertexAttribArray(3);gl.vertexAttrib1f(3,0.);",
        1
    )

    # 5. world() 与 reflection() 传入 v2PBR + PBR贴图阵列，并在主通道跳过原版尖刺多面体树木（阴影通道保留投射真实树影！）
    old_world_pass = "u1(p,'clay',clay?1:0);"
    assert old_world_pass in out
    out = out.replace(old_world_pass, "u1(p,'clay',clay?1:0);u1(p,'v2PBR',useV2PBR?1:0);if(useV2PBR)V3.bindPbrTextures(p);", 1)

    old_world_loop = 'for(let g of groups){\n let b=g.b;if(b&&b.fall>=1)continue'
    old_world_loop_crlf = old_world_loop.replace('\n', '\r\n')
    target_wl = old_world_loop_crlf if old_world_loop_crlf in out else old_world_loop
    assert target_wl in out
    out = out.replace(
        target_wl,
        target_wl + '\n if(pass){if(g.isNewGLB)continue}else{if(useV2PBR&&g.layer===2&&!clay)continue;if(useNewModels&&g.oldReplaced)continue;if(!useNewModels&&g.isNewGLB)continue}',
        1
    )

    old_ref_loop = 'for(const g of groups){\n  if((!g.b&&g.layer!==2)||g.b?.fall||hypot(g.ctr[0]+65,g.ctr[2]+210)>g.r+172)continue'
    old_ref_loop_crlf = old_ref_loop.replace('\n', '\r\n')
    target_rl = old_ref_loop_crlf if old_ref_loop_crlf in out else old_ref_loop
    assert target_rl in out
    out = out.replace(
        target_rl,
        target_rl + '\n  if(useNewModels&&g.oldReplaced)continue;if(!useNewModels&&g.isNewGLB)continue',
        1
    )

    # 6. 九号骑行 1.5s 自动回正
    old_ride_recenter = 'if(!drag&&pace>.12)yaw-=off*(1-Math.exp(-dt*2.6))'
    assert old_ride_recenter in out
    out = out.replace(
        old_ride_recenter,
        'if(!drag&&pace>.12&&(time-lastLookTime>1.5))yaw-=off*(1-Math.exp(-dt*2.2))',
        1
    )

    # 7. 飞行背包向视角方向 3D 飞行
    old_jet_block = (
        ' if(air&&jet&&key("Space")&&key("KeyQ"))u=0\n'
        ' if(moving||u||time>poseEnd)pose=\'\'\n'
        ' let motion=norm(add(mul(forward(),f),mul(right(),s))),walk=jog?(boost?4.68:3.22):room?(boost?7.5:4):(boost?8.2:3.95)*(food>time?1.2:1)\n'
        ' if(!pose&&(moving||gun||jet&&air)){let a=(gun||jet&&air)?yaw:atan2(motion[0],motion[2]);angle+=atan2(sin(a-angle),cos(a-angle))*(1-Math.exp(-dt*18))}\n'
        ' let speed=jet&&air?(boost?69:26):walk\n'
        ' flyFov=mix(flyFov,boost&&jet&&air&&moving?11:0,1-Math.exp(-dt*5))\n'
        ' if(input.stick!==null&&!input.auto)speed*=min(1,hypot(f,s)*1.38)\n'
        ' let N=max(1,Math.ceil(speed*dt/.34)),start=P.slice()\n'
        ' for(let i=0;i<N;i++){\n'
        ' let d=dt/N\n'
        ' if(jet){vy=mix(vy,u*(boost?33:16),1-Math.exp(-d*12));if(!air&&!u)vy=0}\n'
        ' else vy=max(-63,vy-24*d)\n'
        ' let floorY=ground(P[0],P[2],P[1]),ny=min(room?3.22:285,P[1]+vy*d)\n'
        ' if(ny<=floorY+.001||!air&&vy<=0&&ny-floorY<.25){ny=floorY;vy=0;air=false}else air=true\n'
        ' if(vy>0&&!room&&(insideBlock([P[0],ny+2.1,P[2]],.34)||railHit(P[0],ny,P[2],.34,2.1)))vy=0;else P[1]=ny\n'
        ' if(moving)for(let k of [0,2]){let v=P.slice();v[k]+=motion[k]*d*speed;if(!blocked(v)&&(room||v[0]>-540&&v[0]<610&&v[2]>-420&&v[2]<455))P=v}\n'
    )
    old_jet_block_crlf = old_jet_block.replace('\n', '\r\n')
    target_jb = old_jet_block_crlf if old_jet_block_crlf in out else old_jet_block
    assert target_jb in out
    new_jet_block = (
        ' if(air&&jet&&key("Space")&&key("KeyQ"))u=0\n'
        ' if(moving||u||time>poseEnd)pose=\'\'\n'
        ' if(lookMode==="hover"&&!touchDevice&&!dialog&&!phoneOpen&&hoverEdgeDir&&(mode==="life"||mode==="dir"||mode==="box")){yaw-=hoverEdgeDir*dt*1.85*mouseSensMul;lastLookTime=time}\n'
        ' if(document.pointerLockElement===canvas&&(dialog||phoneOpen||mode==="home"||mode==="tour")){document.exitPointerLock?.()}\n'
        ' const jetLift=jet&&(air||u>0||(f>0&&pitch>.12)||(f<0&&pitch<-.12))\n'
        ' const view3d=add(add(mul(forward(yaw,pitch),f),mul(right(),s)),[0,u,0])\n'
        ' const viewLen=hypot(...view3d)\n'
        ' const flyDir=viewLen>1e-4?mul(view3d,1/viewLen):[0,0,0]\n'
        ' let motion=jetLift?[flyDir[0],0,flyDir[2]]:norm(add(mul(forward(),f),mul(right(),s))),walk=jog?(boost?4.68:3.22):room?(boost?7.5:4):(boost?8.2:3.95)*(food>time?1.2:1)\n'
        ' if(!pose&&(moving||gun||jetLift)){let a=(gun||jetLift)?yaw:atan2(motion[0],motion[2]);angle+=atan2(sin(a-angle),cos(a-angle))*(1-Math.exp(-dt*18))}\n'
        ' let speed=jetLift?(boost?69:28):walk\n'
        ' flyFov=mix(flyFov,boost&&jetLift&&(moving||u)?11:0,1-Math.exp(-dt*5))\n'
        ' if(input.stick!==null&&!input.auto)speed*=min(1,hypot(f,s)*1.38)\n'
        ' let N=max(1,Math.ceil(speed*dt/.34)),start=P.slice()\n'
        ' for(let i=0;i<N;i++){\n'
        ' let d=dt/N\n'
        ' if(jet){\n'
        '  const targetVy=jetLift?flyDir[1]*speed:0\n'
        '  vy=mix(vy,targetVy,1-Math.exp(-d*12));if(!air&&targetVy<=0)vy=0\n'
        ' }else vy=max(-63,vy-24*d)\n'
        ' let floorY=ground(P[0],P[2],P[1]),ny=min(room?3.22:285,P[1]+vy*d)\n'
        ' if(ny<=floorY+.001||!air&&vy<=0&&ny-floorY<.25){ny=floorY;vy=0;air=false}else air=true\n'
        ' if(vy>0&&!room&&(insideBlock([P[0],ny+2.1,P[2]],.34)||railHit(P[0],ny,P[2],.34,2.1)))vy=0;else P[1]=ny\n'
        ' if(moving||jetLift)for(let k of [0,2]){let v=P.slice();v[k]+=motion[k]*d*speed;if(!blocked(v)&&(room||v[0]>-540&&v[0]<610&&v[2]>-420&&v[2]<455))P=v}\n'
    )
    out = out.replace(target_jb, new_jet_block, 1)

    # 8. 鼠标锁定/悬停视角、超稳灵敏度、双击空格穿脱喷气背包、滚轮切人称
    old_mouse_block = (
        'function orbit(dx,dy){\n'
        '    if(mode===\'tour\'||mode===\'home\'||dialog)return\n'
        '    const scale=(aim?.0024:.0043)*sensitivity\n'
        '    yaw-=dx*scale\n'
        '    pitch=clamp(pitch-dy*scale,-1.51,1.24)\n'
        '}\n'
        'canvas.onpointerdown=e=>{\n'
        '    if(dialog||mode===\'tour\'||mode===\'home\')return\n'
        '    if(!controlsOn&&e.pointerType===\'touch\'&&!touchDevice){controlsOn=true;syncControls()}\n'
        '    sound()\n'
        '    if(document.pointerLockElement===canvas){\n'
        '        if(e.button===0)fire()\n'
        '        if(e.button===2&&gun)aim=true\n'
        '        return\n'
        '    }\n'
        '    if(!mz.riding&&controlsOn&&!hiddenUI&&e.pointerType!==\'mouse\'&&pointer(e).x<viewW*.5){\n'
        '        startStick(e,true)\n'
        '        return\n'
        '    }\n'
        '    if(drag)return\n'
        '    canvas.setPointerCapture(e.pointerId)\n'
        '    drag={id:e.pointerId,...pointer(e),total:0,button:e.button}\n'
        '    if(gun&&e.button===2)aim=true\n'
        '}\n'
        'canvas.onpointermove=e=>{\n'
        '    if(input.stick===e.pointerId){steer(e);return}\n'
        '    if(drag?.id!==e.pointerId||document.pointerLockElement)return\n'
        '    const {x,y}=pointer(e),dx=x-drag.x,dy=y-drag.y\n'
        '    drag.x=x\n'
        '    drag.y=y\n'
        '    drag.total+=abs(dx)+abs(dy)\n'
        '    orbit(dx,dy)\n'
        '}\n'
        'canvas.onpointerup=e=>{\n'
        '    if(input.stick===e.pointerId){resetStick();return}\n'
        '    if(drag?.id===e.pointerId){\n'
        '        if(drag.total<5&&drag.button===0)fire()\n'
        '        drag=null\n'
        '    }\n'
        '    if(e.button===2)aim=false\n'
        '}\n'
        'canvas.onpointercancel=canvas.onlostpointercapture=e=>{\n'
        '    if(input.stick===e.pointerId)resetStick()\n'
        '    if(drag?.id===e.pointerId){drag=null;aim=false}\n'
        '}\n'
        'document.addEventListener(\'mousemove\',e=>{\n'
        '    if(document.pointerLockElement===canvas)turned?orbit(e.movementY,-e.movementX):orbit(e.movementX,e.movementY)\n'
        '})\n'
        'canvas.ondblclick=e=>{\n'
        '    if(!touchDevice&&!dialog&&(mode===\'life\'||mode===\'dir\'||mode===\'box\'))canvas.requestPointerLock?.()?.catch(()=>{})\n'
        '}'
    )
    old_mouse_block_crlf = old_mouse_block.replace('\n', '\r\n')
    target_mb = old_mouse_block_crlf if old_mouse_block_crlf in out else old_mouse_block
    assert target_mb in out
    new_mouse_block = (
        'let lockHintTimer=0\n'
        'function showLockHint(msg){\n'
        '    const el=document.getElementById("lockHint");if(!el)return\n'
        '    if(msg)el.textContent=msg\n'
        '    el.classList.add("show");clearTimeout(lockHintTimer)\n'
        '    lockHintTimer=setTimeout(()=>el.classList.remove("show"),4200)\n'
        '}\n'
        'document.addEventListener("pointerlockchange",()=>{\n'
        '    const locked=document.pointerLockElement===canvas\n'
        '    const dot=document.getElementById("aimDot");if(dot)dot.style.display=locked?"block":"none"\n'
        '    if(locked)showLockHint("鼠标自由视角已开启 · 双击空格穿脱飞行背包 · 按 Esc/Alt 呼出光标")\n'
        '})\n'
        'window.addEventListener("keydown",e=>{\n'
        '    if((e.key==="Alt"||e.code==="AltLeft"||e.code==="AltRight")&&document.pointerLockElement===canvas){\n'
        '        document.exitPointerLock?.();showLockHint("光标已呼出 · 点击画面恢复鼠标跟随视角")\n'
        '    }\n'
        '    if(e.code==="Space"&&!e.repeat&&!dialog&&!phoneOpen&&!mz.riding&&!room&&(mode==="life"||mode==="box")){\n'
        '        const now=performance.now()\n'
        '        if(now-lastSpaceTap<320){\n'
        '            lastSpaceTap=0;tap("KeyJ")\n'
        '            if(jet){vy=5.8;air=true;showLockHint("已装备喷气背包 · 抬头/低头按 W 朝视角飞行 · 双击空格收起")}\n'
        '            else{showLockHint("已收起喷气背包")}\n'
        '        }else{lastSpaceTap=now}\n'
        '    }\n'
        '})\n'
        'function orbit(dx,dy){\n'
        '    if(mode===\'tour\'||mode===\'home\'||dialog)return\n'
        '    dx=clamp(dx,-120,120);dy=clamp(dy,-120,120)\n'
        '    const scale=(aim?.0012:.0018)*sensitivity*mouseSensMul\n'
        '    yaw-=dx*scale\n'
        '    pitch=clamp(pitch-dy*scale,-1.42,1.28)\n'
        '    lastLookTime=time\n'
        '}\n'
        'canvas.onpointerdown=e=>{\n'
        '    if(dialog||mode===\'tour\'||mode===\'home\')return\n'
        '    if(!controlsOn&&e.pointerType===\'touch\'&&!touchDevice){controlsOn=true;syncControls()}\n'
        '    sound()\n'
        '    if(document.pointerLockElement===canvas){\n'
        '        if(e.button===0)fire()\n'
        '        if(e.button===2&&gun)aim=true\n'
        '        return\n'
        '    }\n'
        '    if(!touchDevice&&e.pointerType===\'mouse\'&&lookMode===\'lock\'&&!phoneOpen&&e.button===0&&!e.altKey&&(mode===\'life\'||mode===\'dir\'||mode===\'box\')){\n'
        '        try{const req=canvas.requestPointerLock?.();if(req&&typeof req.catch==="function")req.catch(()=>{})}catch{}\n'
        '        return\n'
        '    }\n'
        '    if(!mz.riding&&controlsOn&&!hiddenUI&&e.pointerType!==\'mouse\'&&pointer(e).x<viewW*.5){\n'
        '        startStick(e,true)\n'
        '        return\n'
        '    }\n'
        '    if(drag)return\n'
        '    canvas.setPointerCapture(e.pointerId)\n'
        '    drag={id:e.pointerId,...pointer(e),total:0,button:e.button}\n'
        '    if(gun&&e.button===2)aim=true\n'
        '}\n'
        'canvas.onpointermove=e=>{\n'
        '    if(input.stick===e.pointerId){steer(e);return}\n'
        '    if(document.pointerLockElement===canvas)return\n'
        '    if(lookMode===\'hover\'&&!touchDevice&&e.pointerType===\'mouse\'&&!dialog&&!phoneOpen&&(mode===\'life\'||mode===\'dir\'||mode===\'box\')){\n'
        '        const ptNow=pointer(e)\n'
        '        if(hoverLast){orbit((ptNow.x-hoverLast.x)*.78,(ptNow.y-hoverLast.y)*.62)}\n'
        '        hoverLast=ptNow\n'
        '        const edge=viewW*.11\n'
        '        hoverEdgeDir=ptNow.x<edge?-(1-ptNow.x/edge):ptNow.x>viewW-edge?(ptNow.x-(viewW-edge))/edge:0\n'
        '        return\n'
        '    }\n'
        '    hoverEdgeDir=0\n'
        '    if(drag?.id!==e.pointerId)return\n'
        '    const {x,y}=pointer(e),dx=x-drag.x,dy=y-drag.y\n'
        '    drag.x=x\n'
        '    drag.y=y\n'
        '    drag.total+=abs(dx)+abs(dy)\n'
        '    orbit(dx,dy)\n'
        '}\n'
        'canvas.onpointerleave=()=>{hoverLast=null;hoverEdgeDir=0}\n'
        'canvas.onpointerup=e=>{\n'
        '    if(input.stick===e.pointerId){resetStick();return}\n'
        '    if(drag?.id===e.pointerId){\n'
        '        if(drag.total<5&&drag.button===0)fire()\n'
        '        drag=null\n'
        '    }\n'
        '    if(e.button===2)aim=false\n'
        '}\n'
        'canvas.onpointercancel=canvas.onlostpointercapture=e=>{\n'
        '    if(input.stick===e.pointerId)resetStick()\n'
        '    if(drag?.id===e.pointerId){drag=null;aim=false}\n'
        '}\n'
        'document.addEventListener(\'mousemove\',e=>{\n'
        '    if(document.pointerLockElement===canvas)turned?orbit(e.movementY,-e.movementX):orbit(e.movementX,e.movementY)\n'
        '})\n'
        'canvas.ondblclick=e=>{\n'
        '    if(!touchDevice&&!dialog&&(mode===\'life\'||mode===\'dir\'||mode===\'box\'))try{canvas.requestPointerLock?.()?.catch(()=>{})}catch{}\n'
        '}'
    )
    out = out.replace(target_mb, new_mouse_block, 1)

    old_wheel = 'canvas.onwheel=e=>{e.preventDefault();if(mode===\'dir\')zoom=clamp(zoom+Math.sign(e.deltaY)*3,17,94);else dist=clamp(dist+Math.sign(e.deltaY)*.65,2.85,13.5)}'
    assert old_wheel in out
    new_wheel = (
        'canvas.onwheel=e=>{e.preventDefault();if(mode===\'dir\'){zoom=clamp(zoom+Math.sign(e.deltaY)*3,17,94);return}'
        'const sd=Math.sign(e.deltaY);if(sd<0&&!firstPerson&&dist<=2.95){firstPerson=true;updateUi();return}'
        'if(sd>0&&firstPerson){firstPerson=false;dist=3.3;updateUi();return}'
        'dist=clamp(dist+sd*.65,2.85,13.5)}'
    )
    out = out.replace(old_wheel, new_wheel, 1)

    # 9. 流式解码 V2 模型包（含 10 类 matId -> 顶点属性 location=3）
    anchor_upload = 'g.ctr=lerp(mi,ma,.5);g.r=hypot(...sub(ma,mi))*.51+2;g.buf=null\n}\ngl.bindVertexArray(null);'
    anchor_upload_crlf = anchor_upload.replace('\n', '\r\n')
    target_up = anchor_upload_crlf if anchor_upload_crlf in out else anchor_upload
    assert target_up in out

    loader_js = r"""
// === 测试服 V3 次世代模型加载器（平滑折痕顶点法线 + 10 类 matId -> location=3） ===
async function loadNewModelsPack(){
 const statEl = document.getElementById('tbStat');
 const selEl = document.getElementById('tbTeleport');
 const togEl = document.getElementById('tbToggle');
 const pbrEl = document.getElementById('tbPBR');
 const wxEl  = document.getElementById('tbWx');
 const foldEl = document.getElementById('tbFold');
 const barEl  = document.getElementById('testBar');
 const lookEl = document.getElementById('tbLook');
 const sensEl = document.getElementById('tbSens');
 if(foldEl && barEl){
  foldEl.onclick = () => {
   const folded = barEl.classList.toggle('folded');
   foldEl.textContent = folded ? '展开' : '收起';
  };
  if(touchDevice){ barEl.classList.add('folded'); foldEl.textContent = '展开'; }
 }
 pbrEl.onclick = () => {
  useV2PBR = !useV2PBR;
  pbrEl.textContent = useV2PBR ? '画质：UE5 写实' : '画质：V1 原版';
  pbrEl.classList.toggle('pbr', useV2PBR);
  showLockHint(useV2PBR ? '已开启 UE5 写实电影画质（Lumen暖砖反弹/微凹凸PBR/室内视差/真实红枫）' : '已切换为 V1 原版平涂渲染对比');
 };
 const wxModes = [
  ['天气：金秋晴',   () => { skyAuto=false; season=1; night=0; dusk=0; rain=0; summer=false; sun=norm([-.92,.62,.48]); light=view(add(center,mul(sun,1800)),center,620,1,true).M; dirtyShadow=true; }],
  ['天气：金秋黄昏', () => { skyAuto=false; season=0; night=0; dusk=.95; rain=0; summer=false; sun=norm([-.96,.28,.46]); light=view(add(center,mul(sun,1800)),center,620,1,true).M; dirtyShadow=true; }],
  ['天气：璀璨夜景', () => { skyAuto=false; season=2; night=.98; dusk=0; rain=0; summer=false; sun=norm([-.72,.52,.45]); light=view(add(center,mul(sun,1800)),center,620,1,true).M; dirtyShadow=true; }],
  ['天气：盛夏绿荫', () => { skyAuto=false; season=1; night=0; dusk=0; rain=0; summer=true;  sun=norm([-.85,.88,.42]); light=view(add(center,mul(sun,1800)),center,620,1,true).M; dirtyShadow=true; }],
  ['天气：冬日飞雪', () => { skyAuto=false; season=5; night=0; dusk=0; rain=0; summer=false; sun=norm([-.89,.76,.41]); light=view(add(center,mul(sun,1800)),center,620,1,true).M; dirtyShadow=true; }],
 ];
 let wxIdx = 0;
 wxEl.onclick = () => {
  wxIdx = (wxIdx + 1) % wxModes.length;
  wxModes[wxIdx][1]();
  wxEl.textContent = wxModes[wxIdx][0];
  showLockHint('已切换氛围：' + wxModes[wxIdx][0]);
 };
 togEl.onclick = () => {
  useNewModels = !useNewModels;
  togEl.textContent = useNewModels ? '新建模：开' : '原版 v47';
  togEl.classList.toggle('on', useNewModels);
 };
 const lookModes = [['lock','视角：鼠标锁定'],['hover','视角：自由悬停'],['drag','视角：原版拖拽']];
 let lmIdx = 0;
 lookEl.onclick = () => {
  lmIdx = (lmIdx + 1) % lookModes.length;
  lookMode = lookModes[lmIdx][0];
  lookEl.textContent = lookModes[lmIdx][1];
  lookEl.classList.toggle('on', lookMode !== 'drag');
  hoverLast = null; hoverEdgeDir = 0;
  if(lookMode !== 'lock' && document.pointerLockElement === canvas) document.exitPointerLock?.();
 };
 const sensSteps = [[0.42,'灵敏：低'],[0.22,'灵敏：极低'],[0.72,'灵敏：中'],[1.20,'灵敏：高']];
 let smIdx = 0;
 sensEl.onclick = () => {
  smIdx = (smIdx + 1) % sensSteps.length;
  mouseSensMul = sensSteps[smIdx][0];
  sensEl.textContent = sensSteps[smIdx][1];
 };
 document.getElementById('start')?.addEventListener('click', () => {
  if(!touchDevice && lookMode === 'lock'){
   setTimeout(() => { try{ canvas.requestPointerLock?.()?.catch(()=>{}) }catch{} }, 120);
  }
 });
 try {
  V3.initTextures();
  V3.buildFoliage();
  const resp = await fetch('assets/__PACK_FILE__', {cache:'no-store'});
  if(!resp.ok) throw new Error('HTTP ' + resp.status);
  const gzBuf = await resp.arrayBuffer();
  const rawBuf = await new Response(new Blob([gzBuf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const dv = new DataView(rawBuf);
  const hLen = dv.getUint32(0, true);
  const hdr = JSON.parse(new TextDecoder().decode(new Uint8Array(rawBuf, 4, hLen)));
  newModelSet = new Set(hdr.replaced_ids || []);
  for(const g of groups){
   if(g.b && newModelSet.has(g.b.id)) g.oldReplaced = true;
  }
  let off = 4 + hLen;
  let loadedTris = 0;
  const smoothNor = (hdr.stride_bytes === 31);
  for(let mi = 0; mi < hdr.models.length; mi++){
   if(mi > 0 && mi % 2 === 0){
    statEl.textContent = `载入新建模 ${mi}/${hdr.models.length}…`;
    await new Promise(r => requestAnimationFrame(r));
   }
   const rec = hdr.models[mi];
   const n = rec.tris;
   const [cx, cy, cz] = rec.ctr;
   const qPos = new Int16Array(rawBuf.slice(off, off + n * 18)); off += n * 18;
   const qNor = new Int8Array(rawBuf, off, smoothNor ? n * 9 : n * 3); off += smoothNor ? n * 9 : n * 3;
   const qCol = new Uint8Array(rawBuf, off, n * 3); off += n * 3;
   const qMat = new Uint8Array(rawBuf, off, n);     off += n;
   const fbuf = new Float32Array(n * 30); // 每顶点 10 float = 40 字节
   let p = 0;
   for(let i = 0; i < n; i++){
    const cr = qCol[i*3]/255, cg = qCol[i*3+1]/255, cb = qCol[i*3+2]/255;
    const mid = qMat[i];
    const base9 = i * 9;
    for(let k = 0; k < 3; k++){
     fbuf[p++] = cx + qPos[base9 + k*3] / 64;
     fbuf[p++] = cy + qPos[base9 + k*3 + 1] / 64;
     fbuf[p++] = cz + qPos[base9 + k*3 + 2] / 64;
     if(smoothNor){
      fbuf[p++] = qNor[base9 + k*3] / 127;
      fbuf[p++] = qNor[base9 + k*3 + 1] / 127;
      fbuf[p++] = qNor[base9 + k*3 + 2] / 127;
     }else{
      fbuf[p++] = qNor[i*3]/127; fbuf[p++] = qNor[i*3+1]/127; fbuf[p++] = qNor[i*3+2]/127;
     }
     fbuf[p++] = cr; fbuf[p++] = cg; fbuf[p++] = cb;
     fbuf[p++] = mid;
    }
   }
   const vao = gl.createVertexArray();
   gl.bindVertexArray(vao);
   const vbo = gl.createBuffer();
   gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
   gl.bufferData(gl.ARRAY_BUFFER, fbuf, gl.STATIC_DRAW);
   for(let a = 0; a < 3; a++){ gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 3, gl.FLOAT, false, 40, 12*a); }
   gl.enableVertexAttribArray(3); gl.vertexAttribPointer(3, 1, gl.FLOAT, false, 40, 36);
   gl.bindVertexArray(null);
   const ownerBlk = blocks.find(b => b.id === rec.owner) || null;
   groups.push({
    vao, count: n * 3, ctr: rec.ctr, r: rec.r,
    role: 'detail', layer: 0, site: null, b: ownerBlk,
    isNewGLB: true, limit: 0
   });
   loadedTris += n;
   const opt = document.createElement('option');
   opt.value = String(mi);
   opt.textContent = `${String(mi+1).padStart(2,'0')} ${rec.label} (${(n/1000).toFixed(1)}k面)`;
   selEl.appendChild(opt);
  }
  selEl.onchange = () => {
   if(selEl.value === '') return;
   const rec = hdr.models[+selEl.value];
   if(!rec) return;
   if(mode === 'home'){
    const enterBtn = [...document.querySelectorAll('button')].find(b => b.textContent.includes('进入校园'));
    enterBtn?.click();
   }
   room = 0;
   const [tx, tz, tyaw] = rec.tp;
   const ty = terrain(tx, tz);
   P = [tx, ty + .15, tz];
   if(mz && mz.riding){ mz.p = [tx, ty + .15, tz]; mz.a = tyaw; mz.v = 0; }
   angle = tyaw; yaw = tyaw; pitch = -.05;
   if(typeof showToast === 'function') showToast('已传送至新建模：' + rec.label);
  };
  statEl.textContent = `UE5 写实 · ${hdr.models.length} 组 (${(loadedTris/1000).toFixed(0)}k面 · ${touchDevice?'手机60帧优化':'PC全特效'})`;
 } catch(err) {
  console.error('New models pack load error:', err);
  statEl.textContent = '新建模加载失败: ' + err.message;
 }
}
loadNewModelsPack();
"""
    loader_js = loader_js.replace('__PACK_FILE__', pack_file)
    out = out.replace(target_up, target_up + '\n' + loader_js, 1)

    (OUT_DIR / 'index.html').write_text(out, encoding='utf-8')
    print('Wrote V3 Next-Gen test server HTML:', OUT_DIR / 'index.html', f'({len(out)/1e6:.2f} MB)')

if __name__ == '__main__':
    import sys
    if '--html-only' in sys.argv:
        v47_txt = V47_SRC.read_text(encoding='utf-8', errors='ignore')
        hdr = json.loads((ASSETS / 'manifest.json').read_text(encoding='utf-8'))
        patch_test_html(v47_txt, hdr)
    else:
        build_pack()
