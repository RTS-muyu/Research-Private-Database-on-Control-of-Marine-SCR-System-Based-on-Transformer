# -*- coding: utf-8 -*-
"""框2（数据获取：Fluent → 用户）脚本模板（设计文档 7.3.5 / 7.3.6）。

使用方式：
1. 复制本文件并改名；
2. 文件内保持一个顶层主函数，可额外包含一个无参 priority()；
3. 函数签名里写哪些参数，软件就只计算并传入哪些参数；没写的参数不会调用 Fluent；
4. 函数可以没有返回值；
5. species 是 {物种名: 质量分数} 字典；算例未启用物种时该参数不会传入；
6. 参数名只能使用下划线写法：Fluent 字段名中的连字符换成下划线，
   加号换成 _plus。
7. 同一个参数名只计算一次；面报告需要已初始化的流场，未初始化时取不到值。
8. 运行时参数直接写在签名里：flow_time、time_step、iteration；
9. 可选 priority() 声明执行优先级，数字越大越先执行，缺省 0。

==============================================================================
零、运行时参数（与面参数一样写在函数签名里）
==============================================================================

    flow_time       当前物理时间
                    单位：秒        类型：浮点数
                    瞬态为当前流动时间；稳态为 0

    time_step       当前时间步序号
                    单位：无量纲     类型：整数
                    瞬态从 1 开始；稳态为 0

    iteration       当前迭代步数
                    单位：无量纲     类型：整数
                    稳态与瞬态都可用

    优先级          def priority(): return 100
                    数字越大越先执行；读取阶段与写入阶段分别排序，
                    同一阶段内按优先级从高到低执行，相同优先级保持配置顺序。

==============================================================================
一、边界条件参数（7 个；软件按面类型自动取子集）
==============================================================================

    velocity        入口速度大小
                    单位：m/s        类型：标量
                    适用：velocity_inlet（以及走默认契约的面类型）

    pressure        表压（gauge pressure）
                    单位：Pa         类型：标量
                    适用：velocity_inlet、pressure_inlet、pressure_outlet

    temperature     温度
                    单位：K          类型：标量
                    适用：velocity_inlet、pressure_inlet、mass_flow_inlet、
                          pressure_outlet、mass_flow_outlet、wall

    species         各物种质量分数
                    单位：无量纲     类型：字典 {物种名: 质量分数}
                    适用：启用组分输运的入口/出口面；未启用时不会传入

    mass_flow       质量流量
                    单位：kg/s       类型：标量
                    适用：mass_flow_inlet、mass_flow_outlet

    flow_rate       自由出流面的出流比例
                    单位：无量纲     类型：标量（0~1）
                    适用：outflow；其他面类型下同名参数表示面报告 flow_rate
                          （通过面的质量流量，kg/s）

    heat_flux       壁面热流密度
                    单位：W/m²       类型：标量
                    适用：wall

面类型与可用边界条件参数：

    velocity_inlet      速度入口        velocity, pressure, temperature, species
    pressure_inlet      压力入口        pressure, temperature, species
    mass_flow_inlet     质量流量入口    mass_flow, temperature, species
    pressure_outlet     压力出口        pressure, temperature, species
    mass_flow_outlet    质量流量出口    mass_flow, temperature, species
    outflow             自由出流        flow_rate
    wall                壁面            temperature, heat_flux
    其他类型            默认契约        velocity, pressure, temperature, species

==============================================================================
二、面报告类型（surface integrals，14 种）
==============================================================================

    area                面积；不需要场变量，参数名就是 area；单位 m²
    sum                 面心值按面积求和 Σ(φ·|A|)；结果单位 = 场变量单位 × m²
    integral            场变量在面上的面积积分 ∫φ dA；结果单位 = 场变量单位 × m²
    flow_rate           通过面的质量流量；单位 kg/s；参数名就是 flow_rate
                        （outflow 面优先解释为出流比例）
    mass_flow_rate      通过面的质量流量；单位 kg/s；不需要场变量
    volume_flow_rate    通过面的体积流量；单位 m³/s；不需要场变量
    area_weighted_avg   面积加权平均 Σ(φ·|A|)/Σ|A|；结果单位 = 场变量单位
    mass_weighted_avg   质量流量加权平均 Σ(φ·ṁ)/Σṁ；结果单位 = 场变量单位
    facet_avg           面心值面积加权平均；结果单位 = 场变量单位
    vertex_avg          节点值算术平均；结果单位 = 场变量单位
    facet_min           面心值最小值；结果单位 = 场变量单位
    facet_max           面心值最大值；结果单位 = 场变量单位
    vertex_min          节点值最小值；结果单位 = 场变量单位
    vertex_max          节点值最大值；结果单位 = 场变量单位

    参数名规则：<报告类型>_<场变量写法>；场变量写法见第三节。
    mass_flow_rate / volume_flow_rate / area / flow_rate 不接场变量后缀。

==============================================================================
三、场变量总表（Fluent 2025 R1 单相湍流算例实测 133 个）
==============================================================================

    左列为 Fluent 字段名，括号内为参数里的写法（"-"→"_"，"+"→"_plus"）。
    单相、无组分算例可直接使用全部 133 个；启用其他模型后 Fluent 会追加字段：
      组分输运：物种名本身即为字段名，参数写 species_<物种名>；
      多相、UDS、DPM、辐射、自定义场函数：字段名以 Fluent「Report of」
      下拉列表为准，参数写法仍为把字段名中的 "-" 换成 "_"。

    abs-angular-coordinate (abs_angular_coordinate)：绝对角坐标，单位 rad
    absolute-pressure (absolute_pressure)：绝对压力，单位 Pa
    angular-coordinate (angular_coordinate)：角坐标，单位 rad
    anisotropic-adaption-cells (anisotropic_adaption_cells)：各向异性适应单元标记，单位 —
    aspect-ratio (aspect_ratio)：长宽比，单位 —
    axial-coordinate (axial_coordinate)：轴向坐标，单位 m
    axial-velocity (axial_velocity)：轴向速度，单位 m/s
    boundary-cell-dist (boundary_cell_dist)：边界单元距离，单位 m
    boundary-layer-cells (boundary_layer_cells)：边界层单元标记，单位 —
    boundary-normal-dist (boundary_normal_dist)：边界法向距离，单位 m
    boundary-volume-dist (boundary_volume_dist)：边界体积距离，单位 m
    cell-convective-courant-number (cell_convective_courant_number)：单元对流 Courant 数，单位 —
    cell-element-type (cell_element_type)：单元几何类型编号，单位 —
    cell-equiangle-skew (cell_equiangle_skew)：单元等角偏斜，单位 —
    cell-equivolume-skew (cell_equivolume_skew)：单元等体积偏斜，单位 —
    cell-id (cell_id)：单元 ID，单位 —
    cell-parent-index (cell_parent_index)：父单元索引，单位 —
    cell-partition-active (cell_partition_active)：分区活动标记，单位 —
    cell-partition-stored (cell_partition_stored)：分区存储标记，单位 —
    cell-refine-level (cell_refine_level)：单元加密级别，单位 —
    cell-reynolds-number (cell_reynolds_number)：单元雷诺数，单位 —
    cell-type (cell_type)：单元类型编号，单位 —
    cell-volume (cell_volume)：单元体积，单位 m³
    cell-volume-change (cell_volume_change)：单元体积变化，单位 m³
    cell-wall-distance (cell_wall_distance)：单元到壁面距离，单位 m
    cell-weight (cell_weight)：单元权重，单位 —
    cell-zone (cell_zone)：单元区域 ID，单位 —
    density (density)：密度，单位 kg/m³
    density-all (density_all)：密度（全部组分/相），单位 kg/m³
    dp-dx (dp_dx)：压力梯度 ∂p/∂x，单位 Pa/m
    dp-dy (dp_dy)：压力梯度 ∂p/∂y，单位 Pa/m
    dp-dz (dp_dz)：压力梯度 ∂p/∂z，单位 Pa/m
    dx-velocity-dx (dx_velocity_dx)：速度梯度 ∂u/∂x，单位 1/s
    dx-velocity-dy (dx_velocity_dy)：速度梯度 ∂u/∂y，单位 1/s
    dx-velocity-dz (dx_velocity_dz)：速度梯度 ∂u/∂z，单位 1/s
    dy-velocity-dx (dy_velocity_dx)：速度梯度 ∂v/∂x，单位 1/s
    dy-velocity-dy (dy_velocity_dy)：速度梯度 ∂v/∂y，单位 1/s
    dy-velocity-dz (dy_velocity_dz)：速度梯度 ∂v/∂z，单位 1/s
    dz-velocity-dx (dz_velocity_dx)：速度梯度 ∂w/∂x，单位 1/s
    dz-velocity-dy (dz_velocity_dy)：速度梯度 ∂w/∂y，单位 1/s
    dz-velocity-dz (dz_velocity_dz)：速度梯度 ∂w/∂z，单位 1/s
    dynamic-pressure (dynamic_pressure)：动压，单位 Pa
    enthalpy (enthalpy)：焓，单位 J/kg
    entropy (entropy)：熵，单位 J/(kg·K)
    face-area-magnitude (face_area_magnitude)：面面积，单位 m²
    face-handedness (face_handedness)：面朝向标记，单位 —
    heat-flux (heat_flux)：热流密度，单位 W/m²
    heat-transfer-coef (heat_transfer_coef)：传热系数，单位 W/(m²·K)
    heat-transfer-coef-wall (heat_transfer_coef_wall)：壁面传热系数，单位 W/(m²·K)
    heat-transfer-coef-wall-adj (heat_transfer_coef_wall_adj)：基于壁面相邻温度的传热系数，单位 W/(m²·K)
    heat-transfer-coef-yplus (heat_transfer_coef_yplus)：基于 y+ 的传热系数，单位 W/(m²·K)
    helicity (helicity)：螺旋度，单位 m/s²
    interface-overlap-fraction (interface_overlap_fraction)：界面重叠分数，单位 —
    internal-energy (internal_energy)：内能，单位 J/kg
    lambda2-criterion (lambda2_criterion)：λ2 涡判据，单位 1/s²
    mark-poor-elements (mark_poor_elements)：劣质单元标记，单位 —
    mass-imbalance (mass_imbalance)：质量不平衡，单位 kg/s
    mesh-x-velocity (mesh_x_velocity)：网格 x 方向速度，单位 m/s
    mesh-y-velocity (mesh_y_velocity)：网格 y 方向速度，单位 m/s
    mesh-z-velocity (mesh_z_velocity)：网格 z 方向速度，单位 m/s
    nusselt-number (nusselt_number)：努塞尔数，单位 —
    orthogonal-quality (orthogonal_quality)：正交质量，单位 —
    partition-neighbors (partition_neighbors)：分区邻居数，单位 —
    prandtl-number-eff (prandtl_number_eff)：有效普朗特数，单位 —
    prandtl-number-lam (prandtl_number_lam)：层流普朗特数，单位 —
    pressure (pressure)：静压，单位 Pa
    pressure-coefficient (pressure_coefficient)：压力系数，单位 —
    pressure-hessian-indicator (pressure_hessian_indicator)：压力 Hessian 指标，单位 Pa/m²
    production-of-k (production_of_k)：湍动能生成项，单位 kg/(m·s³)
    q-criterion (q_criterion)：Q 涡判据，单位 1/s²
    radial-coordinate (radial_coordinate)：径向坐标，单位 m
    radial-velocity (radial_velocity)：径向速度，单位 m/s
    raw-q-criterion (raw_q_criterion)：原始 Q 涡判据，单位 1/s²
    reference-temperature-at-y+ (reference_temperature_at_y_plus)：y+ 参考温度，单位 K
    rel-axial-velocity (rel_axial_velocity)：相对轴向速度，单位 m/s
    rel-radial-velocity (rel_radial_velocity)：相对径向速度，单位 m/s
    rel-tangential-velocity (rel_tangential_velocity)：相对切向速度，单位 m/s
    rel-total-enthalpy (rel_total_enthalpy)：相对总焓，单位 J/kg
    rel-total-pressure (rel_total_pressure)：相对总压，单位 Pa
    rel-total-temperature (rel_total_temperature)：相对总温，单位 K
    rel-velocity-magnitude (rel_velocity_magnitude)：相对速度大小，单位 m/s
    relative-velocity-angle (relative_velocity_angle)：相对速度角，单位 °
    relative-x-velocity (relative_x_velocity)：相对 x 方向速度，单位 m/s
    relative-y-velocity (relative_y_velocity)：相对 y 方向速度，单位 m/s
    relative-z-velocity (relative_z_velocity)：相对 z 方向速度，单位 m/s
    rothalpy (rothalpy)：转子焓，单位 J/kg
    skin-friction-coef (skin_friction_coef)：壁面摩擦系数，单位 —
    smoothed-cell-refine-level (smoothed_cell_refine_level)：平滑单元加密级别，单位 —
    specific-diss-rate (specific_diss_rate)：比耗散率 ω，单位 1/s
    specific-heat-cp (specific_heat_cp)：定压比热 cp，单位 J/(kg·K)
    stanton-number (stanton_number)：斯坦顿数，单位 —
    strain-rate-mag (strain_rate_mag)：应变率大小，单位 1/s
    tangential-velocity (tangential_velocity)：切向速度，单位 m/s
    temperature (temperature)：静温，单位 K
    thermal-conductivity-eff (thermal_conductivity_eff)：有效导热系数，单位 W/(m·K)
    thermal-conductivity-lam (thermal_conductivity_lam)：层流导热系数，单位 W/(m·K)
    total-enthalpy (total_enthalpy)：总焓，单位 J/kg
    total-enthalpy-deviation (total_enthalpy_deviation)：总焓偏差，单位 J/kg
    total-energy (total_energy)：总能量，单位 J/kg
    total-pressure (total_pressure)：总压，单位 Pa
    total-temperature (total_temperature)：总温，单位 K
    turb-diss-rate (turb_diss_rate)：湍流耗散率 ε，单位 m²/s³
    turb-intensity (turb_intensity)：湍流强度，单位 %
    turb-kinetic-energy (turb_kinetic_energy)：湍动能 k，单位 m²/s²
    turb-reynolds-number-rey (turb_reynolds_number_rey)：湍流雷诺数，单位 —
    velocity-angle (velocity_angle)：速度角，单位 °
    velocity-magnitude (velocity_magnitude)：速度大小，单位 m/s
    viscosity-eff (viscosity_eff)：有效黏度，单位 kg/(m·s)
    viscosity-lam (viscosity_lam)：层流黏度，单位 kg/(m·s)
    viscosity-ratio (viscosity_ratio)：湍流黏度比，单位 —
    viscosity-turb (viscosity_turb)：湍流黏度，单位 kg/(m·s)
    vorticity-mag (vorticity_mag)：涡量大小，单位 1/s
    wall-adjacent-temperature (wall_adjacent_temperature)：壁面相邻单元温度，单位 K
    wall-shear (wall_shear)：壁面剪应力大小，单位 Pa
    wall-temp-thin (wall_temp_thin)：薄壁温度，单位 K
    wall-temperature (wall_temperature)：壁面温度，单位 K
    x-coordinate (x_coordinate)：x 坐标，单位 m
    x-face-area (x_face_area)：面面积 x 分量，单位 m²
    x-velocity (x_velocity)：x 方向速度，单位 m/s
    x-vorticity (x_vorticity)：x 方向涡量，单位 1/s
    x-wall-shear (x_wall_shear)：壁面剪应力 x 分量，单位 Pa
    y-coordinate (y_coordinate)：y 坐标，单位 m
    y-face-area (y_face_area)：面面积 y 分量，单位 m²
    y-plus (y_plus)：y+，单位 —
    y-star (y_star)：y*，单位 —
    y-velocity (y_velocity)：y 方向速度，单位 m/s
    y-vorticity (y_vorticity)：y 方向涡量，单位 1/s
    y-wall-shear (y_wall_shear)：壁面剪应力 y 分量，单位 Pa
    z-coordinate (z_coordinate)：z 坐标，单位 m
    z-face-area (z_face_area)：面面积 z 分量，单位 m²
    z-velocity (z_velocity)：z 方向速度，单位 m/s
    z-vorticity (z_vorticity)：z 方向涡量，单位 1/s
    z-wall-shear (z_wall_shear)：壁面剪应力 z 分量，单位 Pa

    说明：v251 的湍流量字段名是 turb-kinetic-energy、turb-diss-rate、
    specific-diss-rate（不是 turbulent-...）；壁面剪应力是 wall-shear，
    热流密度是 heat-flux（不是 wall-heat-flux）。

==============================================================================
四、完整参数清单（参数名 = 报告前缀 + "_" + 场变量写法）
==============================================================================

------------------------------------------------------------------------------
sum（面积加权总和 Σ(φ·|A|)）
结果单位 = 场变量单位 × m²；共 133 个参数
------------------------------------------------------------------------------

    sum_abs_angular_coordinate    绝对角坐标
    sum_absolute_pressure    绝对压力
    sum_angular_coordinate    角坐标
    sum_anisotropic_adaption_cells    各向异性适应单元标记
    sum_aspect_ratio    长宽比
    sum_axial_coordinate    轴向坐标
    sum_axial_velocity    轴向速度
    sum_boundary_cell_dist    边界单元距离
    sum_boundary_layer_cells    边界层单元标记
    sum_boundary_normal_dist    边界法向距离
    sum_boundary_volume_dist    边界体积距离
    sum_cell_convective_courant_number    单元对流 Courant 数
    sum_cell_element_type    单元几何类型编号
    sum_cell_equiangle_skew    单元等角偏斜
    sum_cell_equivolume_skew    单元等体积偏斜
    sum_cell_id    单元 ID
    sum_cell_parent_index    父单元索引
    sum_cell_partition_active    分区活动标记
    sum_cell_partition_stored    分区存储标记
    sum_cell_refine_level    单元加密级别
    sum_cell_reynolds_number    单元雷诺数
    sum_cell_type    单元类型编号
    sum_cell_volume    单元体积
    sum_cell_volume_change    单元体积变化
    sum_cell_wall_distance    单元到壁面距离
    sum_cell_weight    单元权重
    sum_cell_zone    单元区域 ID
    sum_density    密度
    sum_density_all    密度（全部组分/相）
    sum_dp_dx    压力梯度 ∂p/∂x
    sum_dp_dy    压力梯度 ∂p/∂y
    sum_dp_dz    压力梯度 ∂p/∂z
    sum_dx_velocity_dx    速度梯度 ∂u/∂x
    sum_dx_velocity_dy    速度梯度 ∂u/∂y
    sum_dx_velocity_dz    速度梯度 ∂u/∂z
    sum_dy_velocity_dx    速度梯度 ∂v/∂x
    sum_dy_velocity_dy    速度梯度 ∂v/∂y
    sum_dy_velocity_dz    速度梯度 ∂v/∂z
    sum_dz_velocity_dx    速度梯度 ∂w/∂x
    sum_dz_velocity_dy    速度梯度 ∂w/∂y
    sum_dz_velocity_dz    速度梯度 ∂w/∂z
    sum_dynamic_pressure    动压
    sum_enthalpy    焓
    sum_entropy    熵
    sum_face_area_magnitude    面面积
    sum_face_handedness    面朝向标记
    sum_heat_flux    热流密度
    sum_heat_transfer_coef    传热系数
    sum_heat_transfer_coef_wall    壁面传热系数
    sum_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    sum_heat_transfer_coef_yplus    基于 y+ 的传热系数
    sum_helicity    螺旋度
    sum_interface_overlap_fraction    界面重叠分数
    sum_internal_energy    内能
    sum_lambda2_criterion    λ2 涡判据
    sum_mark_poor_elements    劣质单元标记
    sum_mass_imbalance    质量不平衡
    sum_mesh_x_velocity    网格 x 方向速度
    sum_mesh_y_velocity    网格 y 方向速度
    sum_mesh_z_velocity    网格 z 方向速度
    sum_nusselt_number    努塞尔数
    sum_orthogonal_quality    正交质量
    sum_partition_neighbors    分区邻居数
    sum_prandtl_number_eff    有效普朗特数
    sum_prandtl_number_lam    层流普朗特数
    sum_pressure    静压
    sum_pressure_coefficient    压力系数
    sum_pressure_hessian_indicator    压力 Hessian 指标
    sum_production_of_k    湍动能生成项
    sum_q_criterion    Q 涡判据
    sum_radial_coordinate    径向坐标
    sum_radial_velocity    径向速度
    sum_raw_q_criterion    原始 Q 涡判据
    sum_reference_temperature_at_y_plus    y+ 参考温度
    sum_rel_axial_velocity    相对轴向速度
    sum_rel_radial_velocity    相对径向速度
    sum_rel_tangential_velocity    相对切向速度
    sum_rel_total_enthalpy    相对总焓
    sum_rel_total_pressure    相对总压
    sum_rel_total_temperature    相对总温
    sum_rel_velocity_magnitude    相对速度大小
    sum_relative_velocity_angle    相对速度角
    sum_relative_x_velocity    相对 x 方向速度
    sum_relative_y_velocity    相对 y 方向速度
    sum_relative_z_velocity    相对 z 方向速度
    sum_rothalpy    转子焓
    sum_skin_friction_coef    壁面摩擦系数
    sum_smoothed_cell_refine_level    平滑单元加密级别
    sum_specific_diss_rate    比耗散率 ω
    sum_specific_heat_cp    定压比热 cp
    sum_stanton_number    斯坦顿数
    sum_strain_rate_mag    应变率大小
    sum_tangential_velocity    切向速度
    sum_temperature    静温
    sum_thermal_conductivity_eff    有效导热系数
    sum_thermal_conductivity_lam    层流导热系数
    sum_total_enthalpy    总焓
    sum_total_enthalpy_deviation    总焓偏差
    sum_total_energy    总能量
    sum_total_pressure    总压
    sum_total_temperature    总温
    sum_turb_diss_rate    湍流耗散率 ε
    sum_turb_intensity    湍流强度
    sum_turb_kinetic_energy    湍动能 k
    sum_turb_reynolds_number_rey    湍流雷诺数
    sum_velocity_angle    速度角
    sum_velocity_magnitude    速度大小
    sum_viscosity_eff    有效黏度
    sum_viscosity_lam    层流黏度
    sum_viscosity_ratio    湍流黏度比
    sum_viscosity_turb    湍流黏度
    sum_vorticity_mag    涡量大小
    sum_wall_adjacent_temperature    壁面相邻单元温度
    sum_wall_shear    壁面剪应力大小
    sum_wall_temp_thin    薄壁温度
    sum_wall_temperature    壁面温度
    sum_x_coordinate    x 坐标
    sum_x_face_area    面面积 x 分量
    sum_x_velocity    x 方向速度
    sum_x_vorticity    x 方向涡量
    sum_x_wall_shear    壁面剪应力 x 分量
    sum_y_coordinate    y 坐标
    sum_y_face_area    面面积 y 分量
    sum_y_plus    y+
    sum_y_star    y*
    sum_y_velocity    y 方向速度
    sum_y_vorticity    y 方向涡量
    sum_y_wall_shear    壁面剪应力 y 分量
    sum_z_coordinate    z 坐标
    sum_z_face_area    面面积 z 分量
    sum_z_velocity    z 方向速度
    sum_z_vorticity    z 方向涡量
    sum_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
integral（面积积分 ∫φ dA）
结果单位 = 场变量单位 × m²；共 133 个参数
------------------------------------------------------------------------------

    integral_abs_angular_coordinate    绝对角坐标
    integral_absolute_pressure    绝对压力
    integral_angular_coordinate    角坐标
    integral_anisotropic_adaption_cells    各向异性适应单元标记
    integral_aspect_ratio    长宽比
    integral_axial_coordinate    轴向坐标
    integral_axial_velocity    轴向速度
    integral_boundary_cell_dist    边界单元距离
    integral_boundary_layer_cells    边界层单元标记
    integral_boundary_normal_dist    边界法向距离
    integral_boundary_volume_dist    边界体积距离
    integral_cell_convective_courant_number    单元对流 Courant 数
    integral_cell_element_type    单元几何类型编号
    integral_cell_equiangle_skew    单元等角偏斜
    integral_cell_equivolume_skew    单元等体积偏斜
    integral_cell_id    单元 ID
    integral_cell_parent_index    父单元索引
    integral_cell_partition_active    分区活动标记
    integral_cell_partition_stored    分区存储标记
    integral_cell_refine_level    单元加密级别
    integral_cell_reynolds_number    单元雷诺数
    integral_cell_type    单元类型编号
    integral_cell_volume    单元体积
    integral_cell_volume_change    单元体积变化
    integral_cell_wall_distance    单元到壁面距离
    integral_cell_weight    单元权重
    integral_cell_zone    单元区域 ID
    integral_density    密度
    integral_density_all    密度（全部组分/相）
    integral_dp_dx    压力梯度 ∂p/∂x
    integral_dp_dy    压力梯度 ∂p/∂y
    integral_dp_dz    压力梯度 ∂p/∂z
    integral_dx_velocity_dx    速度梯度 ∂u/∂x
    integral_dx_velocity_dy    速度梯度 ∂u/∂y
    integral_dx_velocity_dz    速度梯度 ∂u/∂z
    integral_dy_velocity_dx    速度梯度 ∂v/∂x
    integral_dy_velocity_dy    速度梯度 ∂v/∂y
    integral_dy_velocity_dz    速度梯度 ∂v/∂z
    integral_dz_velocity_dx    速度梯度 ∂w/∂x
    integral_dz_velocity_dy    速度梯度 ∂w/∂y
    integral_dz_velocity_dz    速度梯度 ∂w/∂z
    integral_dynamic_pressure    动压
    integral_enthalpy    焓
    integral_entropy    熵
    integral_face_area_magnitude    面面积
    integral_face_handedness    面朝向标记
    integral_heat_flux    热流密度
    integral_heat_transfer_coef    传热系数
    integral_heat_transfer_coef_wall    壁面传热系数
    integral_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    integral_heat_transfer_coef_yplus    基于 y+ 的传热系数
    integral_helicity    螺旋度
    integral_interface_overlap_fraction    界面重叠分数
    integral_internal_energy    内能
    integral_lambda2_criterion    λ2 涡判据
    integral_mark_poor_elements    劣质单元标记
    integral_mass_imbalance    质量不平衡
    integral_mesh_x_velocity    网格 x 方向速度
    integral_mesh_y_velocity    网格 y 方向速度
    integral_mesh_z_velocity    网格 z 方向速度
    integral_nusselt_number    努塞尔数
    integral_orthogonal_quality    正交质量
    integral_partition_neighbors    分区邻居数
    integral_prandtl_number_eff    有效普朗特数
    integral_prandtl_number_lam    层流普朗特数
    integral_pressure    静压
    integral_pressure_coefficient    压力系数
    integral_pressure_hessian_indicator    压力 Hessian 指标
    integral_production_of_k    湍动能生成项
    integral_q_criterion    Q 涡判据
    integral_radial_coordinate    径向坐标
    integral_radial_velocity    径向速度
    integral_raw_q_criterion    原始 Q 涡判据
    integral_reference_temperature_at_y_plus    y+ 参考温度
    integral_rel_axial_velocity    相对轴向速度
    integral_rel_radial_velocity    相对径向速度
    integral_rel_tangential_velocity    相对切向速度
    integral_rel_total_enthalpy    相对总焓
    integral_rel_total_pressure    相对总压
    integral_rel_total_temperature    相对总温
    integral_rel_velocity_magnitude    相对速度大小
    integral_relative_velocity_angle    相对速度角
    integral_relative_x_velocity    相对 x 方向速度
    integral_relative_y_velocity    相对 y 方向速度
    integral_relative_z_velocity    相对 z 方向速度
    integral_rothalpy    转子焓
    integral_skin_friction_coef    壁面摩擦系数
    integral_smoothed_cell_refine_level    平滑单元加密级别
    integral_specific_diss_rate    比耗散率 ω
    integral_specific_heat_cp    定压比热 cp
    integral_stanton_number    斯坦顿数
    integral_strain_rate_mag    应变率大小
    integral_tangential_velocity    切向速度
    integral_temperature    静温
    integral_thermal_conductivity_eff    有效导热系数
    integral_thermal_conductivity_lam    层流导热系数
    integral_total_enthalpy    总焓
    integral_total_enthalpy_deviation    总焓偏差
    integral_total_energy    总能量
    integral_total_pressure    总压
    integral_total_temperature    总温
    integral_turb_diss_rate    湍流耗散率 ε
    integral_turb_intensity    湍流强度
    integral_turb_kinetic_energy    湍动能 k
    integral_turb_reynolds_number_rey    湍流雷诺数
    integral_velocity_angle    速度角
    integral_velocity_magnitude    速度大小
    integral_viscosity_eff    有效黏度
    integral_viscosity_lam    层流黏度
    integral_viscosity_ratio    湍流黏度比
    integral_viscosity_turb    湍流黏度
    integral_vorticity_mag    涡量大小
    integral_wall_adjacent_temperature    壁面相邻单元温度
    integral_wall_shear    壁面剪应力大小
    integral_wall_temp_thin    薄壁温度
    integral_wall_temperature    壁面温度
    integral_x_coordinate    x 坐标
    integral_x_face_area    面面积 x 分量
    integral_x_velocity    x 方向速度
    integral_x_vorticity    x 方向涡量
    integral_x_wall_shear    壁面剪应力 x 分量
    integral_y_coordinate    y 坐标
    integral_y_face_area    面面积 y 分量
    integral_y_plus    y+
    integral_y_star    y*
    integral_y_velocity    y 方向速度
    integral_y_vorticity    y 方向涡量
    integral_y_wall_shear    壁面剪应力 y 分量
    integral_z_coordinate    z 坐标
    integral_z_face_area    面面积 z 分量
    integral_z_velocity    z 方向速度
    integral_z_vorticity    z 方向涡量
    integral_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
area_weighted_avg（面积加权平均 Σ(φ·|A|)/Σ|A|）
结果单位 = 场变量单位；共 133 个参数
------------------------------------------------------------------------------

    area_weighted_avg_abs_angular_coordinate    绝对角坐标
    area_weighted_avg_absolute_pressure    绝对压力
    area_weighted_avg_angular_coordinate    角坐标
    area_weighted_avg_anisotropic_adaption_cells    各向异性适应单元标记
    area_weighted_avg_aspect_ratio    长宽比
    area_weighted_avg_axial_coordinate    轴向坐标
    area_weighted_avg_axial_velocity    轴向速度
    area_weighted_avg_boundary_cell_dist    边界单元距离
    area_weighted_avg_boundary_layer_cells    边界层单元标记
    area_weighted_avg_boundary_normal_dist    边界法向距离
    area_weighted_avg_boundary_volume_dist    边界体积距离
    area_weighted_avg_cell_convective_courant_number    单元对流 Courant 数
    area_weighted_avg_cell_element_type    单元几何类型编号
    area_weighted_avg_cell_equiangle_skew    单元等角偏斜
    area_weighted_avg_cell_equivolume_skew    单元等体积偏斜
    area_weighted_avg_cell_id    单元 ID
    area_weighted_avg_cell_parent_index    父单元索引
    area_weighted_avg_cell_partition_active    分区活动标记
    area_weighted_avg_cell_partition_stored    分区存储标记
    area_weighted_avg_cell_refine_level    单元加密级别
    area_weighted_avg_cell_reynolds_number    单元雷诺数
    area_weighted_avg_cell_type    单元类型编号
    area_weighted_avg_cell_volume    单元体积
    area_weighted_avg_cell_volume_change    单元体积变化
    area_weighted_avg_cell_wall_distance    单元到壁面距离
    area_weighted_avg_cell_weight    单元权重
    area_weighted_avg_cell_zone    单元区域 ID
    area_weighted_avg_density    密度
    area_weighted_avg_density_all    密度（全部组分/相）
    area_weighted_avg_dp_dx    压力梯度 ∂p/∂x
    area_weighted_avg_dp_dy    压力梯度 ∂p/∂y
    area_weighted_avg_dp_dz    压力梯度 ∂p/∂z
    area_weighted_avg_dx_velocity_dx    速度梯度 ∂u/∂x
    area_weighted_avg_dx_velocity_dy    速度梯度 ∂u/∂y
    area_weighted_avg_dx_velocity_dz    速度梯度 ∂u/∂z
    area_weighted_avg_dy_velocity_dx    速度梯度 ∂v/∂x
    area_weighted_avg_dy_velocity_dy    速度梯度 ∂v/∂y
    area_weighted_avg_dy_velocity_dz    速度梯度 ∂v/∂z
    area_weighted_avg_dz_velocity_dx    速度梯度 ∂w/∂x
    area_weighted_avg_dz_velocity_dy    速度梯度 ∂w/∂y
    area_weighted_avg_dz_velocity_dz    速度梯度 ∂w/∂z
    area_weighted_avg_dynamic_pressure    动压
    area_weighted_avg_enthalpy    焓
    area_weighted_avg_entropy    熵
    area_weighted_avg_face_area_magnitude    面面积
    area_weighted_avg_face_handedness    面朝向标记
    area_weighted_avg_heat_flux    热流密度
    area_weighted_avg_heat_transfer_coef    传热系数
    area_weighted_avg_heat_transfer_coef_wall    壁面传热系数
    area_weighted_avg_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    area_weighted_avg_heat_transfer_coef_yplus    基于 y+ 的传热系数
    area_weighted_avg_helicity    螺旋度
    area_weighted_avg_interface_overlap_fraction    界面重叠分数
    area_weighted_avg_internal_energy    内能
    area_weighted_avg_lambda2_criterion    λ2 涡判据
    area_weighted_avg_mark_poor_elements    劣质单元标记
    area_weighted_avg_mass_imbalance    质量不平衡
    area_weighted_avg_mesh_x_velocity    网格 x 方向速度
    area_weighted_avg_mesh_y_velocity    网格 y 方向速度
    area_weighted_avg_mesh_z_velocity    网格 z 方向速度
    area_weighted_avg_nusselt_number    努塞尔数
    area_weighted_avg_orthogonal_quality    正交质量
    area_weighted_avg_partition_neighbors    分区邻居数
    area_weighted_avg_prandtl_number_eff    有效普朗特数
    area_weighted_avg_prandtl_number_lam    层流普朗特数
    area_weighted_avg_pressure    静压
    area_weighted_avg_pressure_coefficient    压力系数
    area_weighted_avg_pressure_hessian_indicator    压力 Hessian 指标
    area_weighted_avg_production_of_k    湍动能生成项
    area_weighted_avg_q_criterion    Q 涡判据
    area_weighted_avg_radial_coordinate    径向坐标
    area_weighted_avg_radial_velocity    径向速度
    area_weighted_avg_raw_q_criterion    原始 Q 涡判据
    area_weighted_avg_reference_temperature_at_y_plus    y+ 参考温度
    area_weighted_avg_rel_axial_velocity    相对轴向速度
    area_weighted_avg_rel_radial_velocity    相对径向速度
    area_weighted_avg_rel_tangential_velocity    相对切向速度
    area_weighted_avg_rel_total_enthalpy    相对总焓
    area_weighted_avg_rel_total_pressure    相对总压
    area_weighted_avg_rel_total_temperature    相对总温
    area_weighted_avg_rel_velocity_magnitude    相对速度大小
    area_weighted_avg_relative_velocity_angle    相对速度角
    area_weighted_avg_relative_x_velocity    相对 x 方向速度
    area_weighted_avg_relative_y_velocity    相对 y 方向速度
    area_weighted_avg_relative_z_velocity    相对 z 方向速度
    area_weighted_avg_rothalpy    转子焓
    area_weighted_avg_skin_friction_coef    壁面摩擦系数
    area_weighted_avg_smoothed_cell_refine_level    平滑单元加密级别
    area_weighted_avg_specific_diss_rate    比耗散率 ω
    area_weighted_avg_specific_heat_cp    定压比热 cp
    area_weighted_avg_stanton_number    斯坦顿数
    area_weighted_avg_strain_rate_mag    应变率大小
    area_weighted_avg_tangential_velocity    切向速度
    area_weighted_avg_temperature    静温
    area_weighted_avg_thermal_conductivity_eff    有效导热系数
    area_weighted_avg_thermal_conductivity_lam    层流导热系数
    area_weighted_avg_total_enthalpy    总焓
    area_weighted_avg_total_enthalpy_deviation    总焓偏差
    area_weighted_avg_total_energy    总能量
    area_weighted_avg_total_pressure    总压
    area_weighted_avg_total_temperature    总温
    area_weighted_avg_turb_diss_rate    湍流耗散率 ε
    area_weighted_avg_turb_intensity    湍流强度
    area_weighted_avg_turb_kinetic_energy    湍动能 k
    area_weighted_avg_turb_reynolds_number_rey    湍流雷诺数
    area_weighted_avg_velocity_angle    速度角
    area_weighted_avg_velocity_magnitude    速度大小
    area_weighted_avg_viscosity_eff    有效黏度
    area_weighted_avg_viscosity_lam    层流黏度
    area_weighted_avg_viscosity_ratio    湍流黏度比
    area_weighted_avg_viscosity_turb    湍流黏度
    area_weighted_avg_vorticity_mag    涡量大小
    area_weighted_avg_wall_adjacent_temperature    壁面相邻单元温度
    area_weighted_avg_wall_shear    壁面剪应力大小
    area_weighted_avg_wall_temp_thin    薄壁温度
    area_weighted_avg_wall_temperature    壁面温度
    area_weighted_avg_x_coordinate    x 坐标
    area_weighted_avg_x_face_area    面面积 x 分量
    area_weighted_avg_x_velocity    x 方向速度
    area_weighted_avg_x_vorticity    x 方向涡量
    area_weighted_avg_x_wall_shear    壁面剪应力 x 分量
    area_weighted_avg_y_coordinate    y 坐标
    area_weighted_avg_y_face_area    面面积 y 分量
    area_weighted_avg_y_plus    y+
    area_weighted_avg_y_star    y*
    area_weighted_avg_y_velocity    y 方向速度
    area_weighted_avg_y_vorticity    y 方向涡量
    area_weighted_avg_y_wall_shear    壁面剪应力 y 分量
    area_weighted_avg_z_coordinate    z 坐标
    area_weighted_avg_z_face_area    面面积 z 分量
    area_weighted_avg_z_velocity    z 方向速度
    area_weighted_avg_z_vorticity    z 方向涡量
    area_weighted_avg_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
mass_weighted_avg（质量流量加权平均 Σ(φ·ṁ)/Σṁ）
结果单位 = 场变量单位；共 133 个参数
------------------------------------------------------------------------------

    mass_weighted_avg_abs_angular_coordinate    绝对角坐标
    mass_weighted_avg_absolute_pressure    绝对压力
    mass_weighted_avg_angular_coordinate    角坐标
    mass_weighted_avg_anisotropic_adaption_cells    各向异性适应单元标记
    mass_weighted_avg_aspect_ratio    长宽比
    mass_weighted_avg_axial_coordinate    轴向坐标
    mass_weighted_avg_axial_velocity    轴向速度
    mass_weighted_avg_boundary_cell_dist    边界单元距离
    mass_weighted_avg_boundary_layer_cells    边界层单元标记
    mass_weighted_avg_boundary_normal_dist    边界法向距离
    mass_weighted_avg_boundary_volume_dist    边界体积距离
    mass_weighted_avg_cell_convective_courant_number    单元对流 Courant 数
    mass_weighted_avg_cell_element_type    单元几何类型编号
    mass_weighted_avg_cell_equiangle_skew    单元等角偏斜
    mass_weighted_avg_cell_equivolume_skew    单元等体积偏斜
    mass_weighted_avg_cell_id    单元 ID
    mass_weighted_avg_cell_parent_index    父单元索引
    mass_weighted_avg_cell_partition_active    分区活动标记
    mass_weighted_avg_cell_partition_stored    分区存储标记
    mass_weighted_avg_cell_refine_level    单元加密级别
    mass_weighted_avg_cell_reynolds_number    单元雷诺数
    mass_weighted_avg_cell_type    单元类型编号
    mass_weighted_avg_cell_volume    单元体积
    mass_weighted_avg_cell_volume_change    单元体积变化
    mass_weighted_avg_cell_wall_distance    单元到壁面距离
    mass_weighted_avg_cell_weight    单元权重
    mass_weighted_avg_cell_zone    单元区域 ID
    mass_weighted_avg_density    密度
    mass_weighted_avg_density_all    密度（全部组分/相）
    mass_weighted_avg_dp_dx    压力梯度 ∂p/∂x
    mass_weighted_avg_dp_dy    压力梯度 ∂p/∂y
    mass_weighted_avg_dp_dz    压力梯度 ∂p/∂z
    mass_weighted_avg_dx_velocity_dx    速度梯度 ∂u/∂x
    mass_weighted_avg_dx_velocity_dy    速度梯度 ∂u/∂y
    mass_weighted_avg_dx_velocity_dz    速度梯度 ∂u/∂z
    mass_weighted_avg_dy_velocity_dx    速度梯度 ∂v/∂x
    mass_weighted_avg_dy_velocity_dy    速度梯度 ∂v/∂y
    mass_weighted_avg_dy_velocity_dz    速度梯度 ∂v/∂z
    mass_weighted_avg_dz_velocity_dx    速度梯度 ∂w/∂x
    mass_weighted_avg_dz_velocity_dy    速度梯度 ∂w/∂y
    mass_weighted_avg_dz_velocity_dz    速度梯度 ∂w/∂z
    mass_weighted_avg_dynamic_pressure    动压
    mass_weighted_avg_enthalpy    焓
    mass_weighted_avg_entropy    熵
    mass_weighted_avg_face_area_magnitude    面面积
    mass_weighted_avg_face_handedness    面朝向标记
    mass_weighted_avg_heat_flux    热流密度
    mass_weighted_avg_heat_transfer_coef    传热系数
    mass_weighted_avg_heat_transfer_coef_wall    壁面传热系数
    mass_weighted_avg_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    mass_weighted_avg_heat_transfer_coef_yplus    基于 y+ 的传热系数
    mass_weighted_avg_helicity    螺旋度
    mass_weighted_avg_interface_overlap_fraction    界面重叠分数
    mass_weighted_avg_internal_energy    内能
    mass_weighted_avg_lambda2_criterion    λ2 涡判据
    mass_weighted_avg_mark_poor_elements    劣质单元标记
    mass_weighted_avg_mass_imbalance    质量不平衡
    mass_weighted_avg_mesh_x_velocity    网格 x 方向速度
    mass_weighted_avg_mesh_y_velocity    网格 y 方向速度
    mass_weighted_avg_mesh_z_velocity    网格 z 方向速度
    mass_weighted_avg_nusselt_number    努塞尔数
    mass_weighted_avg_orthogonal_quality    正交质量
    mass_weighted_avg_partition_neighbors    分区邻居数
    mass_weighted_avg_prandtl_number_eff    有效普朗特数
    mass_weighted_avg_prandtl_number_lam    层流普朗特数
    mass_weighted_avg_pressure    静压
    mass_weighted_avg_pressure_coefficient    压力系数
    mass_weighted_avg_pressure_hessian_indicator    压力 Hessian 指标
    mass_weighted_avg_production_of_k    湍动能生成项
    mass_weighted_avg_q_criterion    Q 涡判据
    mass_weighted_avg_radial_coordinate    径向坐标
    mass_weighted_avg_radial_velocity    径向速度
    mass_weighted_avg_raw_q_criterion    原始 Q 涡判据
    mass_weighted_avg_reference_temperature_at_y_plus    y+ 参考温度
    mass_weighted_avg_rel_axial_velocity    相对轴向速度
    mass_weighted_avg_rel_radial_velocity    相对径向速度
    mass_weighted_avg_rel_tangential_velocity    相对切向速度
    mass_weighted_avg_rel_total_enthalpy    相对总焓
    mass_weighted_avg_rel_total_pressure    相对总压
    mass_weighted_avg_rel_total_temperature    相对总温
    mass_weighted_avg_rel_velocity_magnitude    相对速度大小
    mass_weighted_avg_relative_velocity_angle    相对速度角
    mass_weighted_avg_relative_x_velocity    相对 x 方向速度
    mass_weighted_avg_relative_y_velocity    相对 y 方向速度
    mass_weighted_avg_relative_z_velocity    相对 z 方向速度
    mass_weighted_avg_rothalpy    转子焓
    mass_weighted_avg_skin_friction_coef    壁面摩擦系数
    mass_weighted_avg_smoothed_cell_refine_level    平滑单元加密级别
    mass_weighted_avg_specific_diss_rate    比耗散率 ω
    mass_weighted_avg_specific_heat_cp    定压比热 cp
    mass_weighted_avg_stanton_number    斯坦顿数
    mass_weighted_avg_strain_rate_mag    应变率大小
    mass_weighted_avg_tangential_velocity    切向速度
    mass_weighted_avg_temperature    静温
    mass_weighted_avg_thermal_conductivity_eff    有效导热系数
    mass_weighted_avg_thermal_conductivity_lam    层流导热系数
    mass_weighted_avg_total_enthalpy    总焓
    mass_weighted_avg_total_enthalpy_deviation    总焓偏差
    mass_weighted_avg_total_energy    总能量
    mass_weighted_avg_total_pressure    总压
    mass_weighted_avg_total_temperature    总温
    mass_weighted_avg_turb_diss_rate    湍流耗散率 ε
    mass_weighted_avg_turb_intensity    湍流强度
    mass_weighted_avg_turb_kinetic_energy    湍动能 k
    mass_weighted_avg_turb_reynolds_number_rey    湍流雷诺数
    mass_weighted_avg_velocity_angle    速度角
    mass_weighted_avg_velocity_magnitude    速度大小
    mass_weighted_avg_viscosity_eff    有效黏度
    mass_weighted_avg_viscosity_lam    层流黏度
    mass_weighted_avg_viscosity_ratio    湍流黏度比
    mass_weighted_avg_viscosity_turb    湍流黏度
    mass_weighted_avg_vorticity_mag    涡量大小
    mass_weighted_avg_wall_adjacent_temperature    壁面相邻单元温度
    mass_weighted_avg_wall_shear    壁面剪应力大小
    mass_weighted_avg_wall_temp_thin    薄壁温度
    mass_weighted_avg_wall_temperature    壁面温度
    mass_weighted_avg_x_coordinate    x 坐标
    mass_weighted_avg_x_face_area    面面积 x 分量
    mass_weighted_avg_x_velocity    x 方向速度
    mass_weighted_avg_x_vorticity    x 方向涡量
    mass_weighted_avg_x_wall_shear    壁面剪应力 x 分量
    mass_weighted_avg_y_coordinate    y 坐标
    mass_weighted_avg_y_face_area    面面积 y 分量
    mass_weighted_avg_y_plus    y+
    mass_weighted_avg_y_star    y*
    mass_weighted_avg_y_velocity    y 方向速度
    mass_weighted_avg_y_vorticity    y 方向涡量
    mass_weighted_avg_y_wall_shear    壁面剪应力 y 分量
    mass_weighted_avg_z_coordinate    z 坐标
    mass_weighted_avg_z_face_area    面面积 z 分量
    mass_weighted_avg_z_velocity    z 方向速度
    mass_weighted_avg_z_vorticity    z 方向涡量
    mass_weighted_avg_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
facet_avg（面心值面积加权平均）
结果单位 = 场变量单位；共 133 个参数
------------------------------------------------------------------------------

    facet_avg_abs_angular_coordinate    绝对角坐标
    facet_avg_absolute_pressure    绝对压力
    facet_avg_angular_coordinate    角坐标
    facet_avg_anisotropic_adaption_cells    各向异性适应单元标记
    facet_avg_aspect_ratio    长宽比
    facet_avg_axial_coordinate    轴向坐标
    facet_avg_axial_velocity    轴向速度
    facet_avg_boundary_cell_dist    边界单元距离
    facet_avg_boundary_layer_cells    边界层单元标记
    facet_avg_boundary_normal_dist    边界法向距离
    facet_avg_boundary_volume_dist    边界体积距离
    facet_avg_cell_convective_courant_number    单元对流 Courant 数
    facet_avg_cell_element_type    单元几何类型编号
    facet_avg_cell_equiangle_skew    单元等角偏斜
    facet_avg_cell_equivolume_skew    单元等体积偏斜
    facet_avg_cell_id    单元 ID
    facet_avg_cell_parent_index    父单元索引
    facet_avg_cell_partition_active    分区活动标记
    facet_avg_cell_partition_stored    分区存储标记
    facet_avg_cell_refine_level    单元加密级别
    facet_avg_cell_reynolds_number    单元雷诺数
    facet_avg_cell_type    单元类型编号
    facet_avg_cell_volume    单元体积
    facet_avg_cell_volume_change    单元体积变化
    facet_avg_cell_wall_distance    单元到壁面距离
    facet_avg_cell_weight    单元权重
    facet_avg_cell_zone    单元区域 ID
    facet_avg_density    密度
    facet_avg_density_all    密度（全部组分/相）
    facet_avg_dp_dx    压力梯度 ∂p/∂x
    facet_avg_dp_dy    压力梯度 ∂p/∂y
    facet_avg_dp_dz    压力梯度 ∂p/∂z
    facet_avg_dx_velocity_dx    速度梯度 ∂u/∂x
    facet_avg_dx_velocity_dy    速度梯度 ∂u/∂y
    facet_avg_dx_velocity_dz    速度梯度 ∂u/∂z
    facet_avg_dy_velocity_dx    速度梯度 ∂v/∂x
    facet_avg_dy_velocity_dy    速度梯度 ∂v/∂y
    facet_avg_dy_velocity_dz    速度梯度 ∂v/∂z
    facet_avg_dz_velocity_dx    速度梯度 ∂w/∂x
    facet_avg_dz_velocity_dy    速度梯度 ∂w/∂y
    facet_avg_dz_velocity_dz    速度梯度 ∂w/∂z
    facet_avg_dynamic_pressure    动压
    facet_avg_enthalpy    焓
    facet_avg_entropy    熵
    facet_avg_face_area_magnitude    面面积
    facet_avg_face_handedness    面朝向标记
    facet_avg_heat_flux    热流密度
    facet_avg_heat_transfer_coef    传热系数
    facet_avg_heat_transfer_coef_wall    壁面传热系数
    facet_avg_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    facet_avg_heat_transfer_coef_yplus    基于 y+ 的传热系数
    facet_avg_helicity    螺旋度
    facet_avg_interface_overlap_fraction    界面重叠分数
    facet_avg_internal_energy    内能
    facet_avg_lambda2_criterion    λ2 涡判据
    facet_avg_mark_poor_elements    劣质单元标记
    facet_avg_mass_imbalance    质量不平衡
    facet_avg_mesh_x_velocity    网格 x 方向速度
    facet_avg_mesh_y_velocity    网格 y 方向速度
    facet_avg_mesh_z_velocity    网格 z 方向速度
    facet_avg_nusselt_number    努塞尔数
    facet_avg_orthogonal_quality    正交质量
    facet_avg_partition_neighbors    分区邻居数
    facet_avg_prandtl_number_eff    有效普朗特数
    facet_avg_prandtl_number_lam    层流普朗特数
    facet_avg_pressure    静压
    facet_avg_pressure_coefficient    压力系数
    facet_avg_pressure_hessian_indicator    压力 Hessian 指标
    facet_avg_production_of_k    湍动能生成项
    facet_avg_q_criterion    Q 涡判据
    facet_avg_radial_coordinate    径向坐标
    facet_avg_radial_velocity    径向速度
    facet_avg_raw_q_criterion    原始 Q 涡判据
    facet_avg_reference_temperature_at_y_plus    y+ 参考温度
    facet_avg_rel_axial_velocity    相对轴向速度
    facet_avg_rel_radial_velocity    相对径向速度
    facet_avg_rel_tangential_velocity    相对切向速度
    facet_avg_rel_total_enthalpy    相对总焓
    facet_avg_rel_total_pressure    相对总压
    facet_avg_rel_total_temperature    相对总温
    facet_avg_rel_velocity_magnitude    相对速度大小
    facet_avg_relative_velocity_angle    相对速度角
    facet_avg_relative_x_velocity    相对 x 方向速度
    facet_avg_relative_y_velocity    相对 y 方向速度
    facet_avg_relative_z_velocity    相对 z 方向速度
    facet_avg_rothalpy    转子焓
    facet_avg_skin_friction_coef    壁面摩擦系数
    facet_avg_smoothed_cell_refine_level    平滑单元加密级别
    facet_avg_specific_diss_rate    比耗散率 ω
    facet_avg_specific_heat_cp    定压比热 cp
    facet_avg_stanton_number    斯坦顿数
    facet_avg_strain_rate_mag    应变率大小
    facet_avg_tangential_velocity    切向速度
    facet_avg_temperature    静温
    facet_avg_thermal_conductivity_eff    有效导热系数
    facet_avg_thermal_conductivity_lam    层流导热系数
    facet_avg_total_enthalpy    总焓
    facet_avg_total_enthalpy_deviation    总焓偏差
    facet_avg_total_energy    总能量
    facet_avg_total_pressure    总压
    facet_avg_total_temperature    总温
    facet_avg_turb_diss_rate    湍流耗散率 ε
    facet_avg_turb_intensity    湍流强度
    facet_avg_turb_kinetic_energy    湍动能 k
    facet_avg_turb_reynolds_number_rey    湍流雷诺数
    facet_avg_velocity_angle    速度角
    facet_avg_velocity_magnitude    速度大小
    facet_avg_viscosity_eff    有效黏度
    facet_avg_viscosity_lam    层流黏度
    facet_avg_viscosity_ratio    湍流黏度比
    facet_avg_viscosity_turb    湍流黏度
    facet_avg_vorticity_mag    涡量大小
    facet_avg_wall_adjacent_temperature    壁面相邻单元温度
    facet_avg_wall_shear    壁面剪应力大小
    facet_avg_wall_temp_thin    薄壁温度
    facet_avg_wall_temperature    壁面温度
    facet_avg_x_coordinate    x 坐标
    facet_avg_x_face_area    面面积 x 分量
    facet_avg_x_velocity    x 方向速度
    facet_avg_x_vorticity    x 方向涡量
    facet_avg_x_wall_shear    壁面剪应力 x 分量
    facet_avg_y_coordinate    y 坐标
    facet_avg_y_face_area    面面积 y 分量
    facet_avg_y_plus    y+
    facet_avg_y_star    y*
    facet_avg_y_velocity    y 方向速度
    facet_avg_y_vorticity    y 方向涡量
    facet_avg_y_wall_shear    壁面剪应力 y 分量
    facet_avg_z_coordinate    z 坐标
    facet_avg_z_face_area    面面积 z 分量
    facet_avg_z_velocity    z 方向速度
    facet_avg_z_vorticity    z 方向涡量
    facet_avg_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
vertex_avg（节点值算术平均）
结果单位 = 场变量单位；共 133 个参数
------------------------------------------------------------------------------

    vertex_avg_abs_angular_coordinate    绝对角坐标
    vertex_avg_absolute_pressure    绝对压力
    vertex_avg_angular_coordinate    角坐标
    vertex_avg_anisotropic_adaption_cells    各向异性适应单元标记
    vertex_avg_aspect_ratio    长宽比
    vertex_avg_axial_coordinate    轴向坐标
    vertex_avg_axial_velocity    轴向速度
    vertex_avg_boundary_cell_dist    边界单元距离
    vertex_avg_boundary_layer_cells    边界层单元标记
    vertex_avg_boundary_normal_dist    边界法向距离
    vertex_avg_boundary_volume_dist    边界体积距离
    vertex_avg_cell_convective_courant_number    单元对流 Courant 数
    vertex_avg_cell_element_type    单元几何类型编号
    vertex_avg_cell_equiangle_skew    单元等角偏斜
    vertex_avg_cell_equivolume_skew    单元等体积偏斜
    vertex_avg_cell_id    单元 ID
    vertex_avg_cell_parent_index    父单元索引
    vertex_avg_cell_partition_active    分区活动标记
    vertex_avg_cell_partition_stored    分区存储标记
    vertex_avg_cell_refine_level    单元加密级别
    vertex_avg_cell_reynolds_number    单元雷诺数
    vertex_avg_cell_type    单元类型编号
    vertex_avg_cell_volume    单元体积
    vertex_avg_cell_volume_change    单元体积变化
    vertex_avg_cell_wall_distance    单元到壁面距离
    vertex_avg_cell_weight    单元权重
    vertex_avg_cell_zone    单元区域 ID
    vertex_avg_density    密度
    vertex_avg_density_all    密度（全部组分/相）
    vertex_avg_dp_dx    压力梯度 ∂p/∂x
    vertex_avg_dp_dy    压力梯度 ∂p/∂y
    vertex_avg_dp_dz    压力梯度 ∂p/∂z
    vertex_avg_dx_velocity_dx    速度梯度 ∂u/∂x
    vertex_avg_dx_velocity_dy    速度梯度 ∂u/∂y
    vertex_avg_dx_velocity_dz    速度梯度 ∂u/∂z
    vertex_avg_dy_velocity_dx    速度梯度 ∂v/∂x
    vertex_avg_dy_velocity_dy    速度梯度 ∂v/∂y
    vertex_avg_dy_velocity_dz    速度梯度 ∂v/∂z
    vertex_avg_dz_velocity_dx    速度梯度 ∂w/∂x
    vertex_avg_dz_velocity_dy    速度梯度 ∂w/∂y
    vertex_avg_dz_velocity_dz    速度梯度 ∂w/∂z
    vertex_avg_dynamic_pressure    动压
    vertex_avg_enthalpy    焓
    vertex_avg_entropy    熵
    vertex_avg_face_area_magnitude    面面积
    vertex_avg_face_handedness    面朝向标记
    vertex_avg_heat_flux    热流密度
    vertex_avg_heat_transfer_coef    传热系数
    vertex_avg_heat_transfer_coef_wall    壁面传热系数
    vertex_avg_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    vertex_avg_heat_transfer_coef_yplus    基于 y+ 的传热系数
    vertex_avg_helicity    螺旋度
    vertex_avg_interface_overlap_fraction    界面重叠分数
    vertex_avg_internal_energy    内能
    vertex_avg_lambda2_criterion    λ2 涡判据
    vertex_avg_mark_poor_elements    劣质单元标记
    vertex_avg_mass_imbalance    质量不平衡
    vertex_avg_mesh_x_velocity    网格 x 方向速度
    vertex_avg_mesh_y_velocity    网格 y 方向速度
    vertex_avg_mesh_z_velocity    网格 z 方向速度
    vertex_avg_nusselt_number    努塞尔数
    vertex_avg_orthogonal_quality    正交质量
    vertex_avg_partition_neighbors    分区邻居数
    vertex_avg_prandtl_number_eff    有效普朗特数
    vertex_avg_prandtl_number_lam    层流普朗特数
    vertex_avg_pressure    静压
    vertex_avg_pressure_coefficient    压力系数
    vertex_avg_pressure_hessian_indicator    压力 Hessian 指标
    vertex_avg_production_of_k    湍动能生成项
    vertex_avg_q_criterion    Q 涡判据
    vertex_avg_radial_coordinate    径向坐标
    vertex_avg_radial_velocity    径向速度
    vertex_avg_raw_q_criterion    原始 Q 涡判据
    vertex_avg_reference_temperature_at_y_plus    y+ 参考温度
    vertex_avg_rel_axial_velocity    相对轴向速度
    vertex_avg_rel_radial_velocity    相对径向速度
    vertex_avg_rel_tangential_velocity    相对切向速度
    vertex_avg_rel_total_enthalpy    相对总焓
    vertex_avg_rel_total_pressure    相对总压
    vertex_avg_rel_total_temperature    相对总温
    vertex_avg_rel_velocity_magnitude    相对速度大小
    vertex_avg_relative_velocity_angle    相对速度角
    vertex_avg_relative_x_velocity    相对 x 方向速度
    vertex_avg_relative_y_velocity    相对 y 方向速度
    vertex_avg_relative_z_velocity    相对 z 方向速度
    vertex_avg_rothalpy    转子焓
    vertex_avg_skin_friction_coef    壁面摩擦系数
    vertex_avg_smoothed_cell_refine_level    平滑单元加密级别
    vertex_avg_specific_diss_rate    比耗散率 ω
    vertex_avg_specific_heat_cp    定压比热 cp
    vertex_avg_stanton_number    斯坦顿数
    vertex_avg_strain_rate_mag    应变率大小
    vertex_avg_tangential_velocity    切向速度
    vertex_avg_temperature    静温
    vertex_avg_thermal_conductivity_eff    有效导热系数
    vertex_avg_thermal_conductivity_lam    层流导热系数
    vertex_avg_total_enthalpy    总焓
    vertex_avg_total_enthalpy_deviation    总焓偏差
    vertex_avg_total_energy    总能量
    vertex_avg_total_pressure    总压
    vertex_avg_total_temperature    总温
    vertex_avg_turb_diss_rate    湍流耗散率 ε
    vertex_avg_turb_intensity    湍流强度
    vertex_avg_turb_kinetic_energy    湍动能 k
    vertex_avg_turb_reynolds_number_rey    湍流雷诺数
    vertex_avg_velocity_angle    速度角
    vertex_avg_velocity_magnitude    速度大小
    vertex_avg_viscosity_eff    有效黏度
    vertex_avg_viscosity_lam    层流黏度
    vertex_avg_viscosity_ratio    湍流黏度比
    vertex_avg_viscosity_turb    湍流黏度
    vertex_avg_vorticity_mag    涡量大小
    vertex_avg_wall_adjacent_temperature    壁面相邻单元温度
    vertex_avg_wall_shear    壁面剪应力大小
    vertex_avg_wall_temp_thin    薄壁温度
    vertex_avg_wall_temperature    壁面温度
    vertex_avg_x_coordinate    x 坐标
    vertex_avg_x_face_area    面面积 x 分量
    vertex_avg_x_velocity    x 方向速度
    vertex_avg_x_vorticity    x 方向涡量
    vertex_avg_x_wall_shear    壁面剪应力 x 分量
    vertex_avg_y_coordinate    y 坐标
    vertex_avg_y_face_area    面面积 y 分量
    vertex_avg_y_plus    y+
    vertex_avg_y_star    y*
    vertex_avg_y_velocity    y 方向速度
    vertex_avg_y_vorticity    y 方向涡量
    vertex_avg_y_wall_shear    壁面剪应力 y 分量
    vertex_avg_z_coordinate    z 坐标
    vertex_avg_z_face_area    面面积 z 分量
    vertex_avg_z_velocity    z 方向速度
    vertex_avg_z_vorticity    z 方向涡量
    vertex_avg_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
facet_min（面心值最小值）
结果单位 = 场变量单位；共 133 个参数
------------------------------------------------------------------------------

    facet_min_abs_angular_coordinate    绝对角坐标
    facet_min_absolute_pressure    绝对压力
    facet_min_angular_coordinate    角坐标
    facet_min_anisotropic_adaption_cells    各向异性适应单元标记
    facet_min_aspect_ratio    长宽比
    facet_min_axial_coordinate    轴向坐标
    facet_min_axial_velocity    轴向速度
    facet_min_boundary_cell_dist    边界单元距离
    facet_min_boundary_layer_cells    边界层单元标记
    facet_min_boundary_normal_dist    边界法向距离
    facet_min_boundary_volume_dist    边界体积距离
    facet_min_cell_convective_courant_number    单元对流 Courant 数
    facet_min_cell_element_type    单元几何类型编号
    facet_min_cell_equiangle_skew    单元等角偏斜
    facet_min_cell_equivolume_skew    单元等体积偏斜
    facet_min_cell_id    单元 ID
    facet_min_cell_parent_index    父单元索引
    facet_min_cell_partition_active    分区活动标记
    facet_min_cell_partition_stored    分区存储标记
    facet_min_cell_refine_level    单元加密级别
    facet_min_cell_reynolds_number    单元雷诺数
    facet_min_cell_type    单元类型编号
    facet_min_cell_volume    单元体积
    facet_min_cell_volume_change    单元体积变化
    facet_min_cell_wall_distance    单元到壁面距离
    facet_min_cell_weight    单元权重
    facet_min_cell_zone    单元区域 ID
    facet_min_density    密度
    facet_min_density_all    密度（全部组分/相）
    facet_min_dp_dx    压力梯度 ∂p/∂x
    facet_min_dp_dy    压力梯度 ∂p/∂y
    facet_min_dp_dz    压力梯度 ∂p/∂z
    facet_min_dx_velocity_dx    速度梯度 ∂u/∂x
    facet_min_dx_velocity_dy    速度梯度 ∂u/∂y
    facet_min_dx_velocity_dz    速度梯度 ∂u/∂z
    facet_min_dy_velocity_dx    速度梯度 ∂v/∂x
    facet_min_dy_velocity_dy    速度梯度 ∂v/∂y
    facet_min_dy_velocity_dz    速度梯度 ∂v/∂z
    facet_min_dz_velocity_dx    速度梯度 ∂w/∂x
    facet_min_dz_velocity_dy    速度梯度 ∂w/∂y
    facet_min_dz_velocity_dz    速度梯度 ∂w/∂z
    facet_min_dynamic_pressure    动压
    facet_min_enthalpy    焓
    facet_min_entropy    熵
    facet_min_face_area_magnitude    面面积
    facet_min_face_handedness    面朝向标记
    facet_min_heat_flux    热流密度
    facet_min_heat_transfer_coef    传热系数
    facet_min_heat_transfer_coef_wall    壁面传热系数
    facet_min_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    facet_min_heat_transfer_coef_yplus    基于 y+ 的传热系数
    facet_min_helicity    螺旋度
    facet_min_interface_overlap_fraction    界面重叠分数
    facet_min_internal_energy    内能
    facet_min_lambda2_criterion    λ2 涡判据
    facet_min_mark_poor_elements    劣质单元标记
    facet_min_mass_imbalance    质量不平衡
    facet_min_mesh_x_velocity    网格 x 方向速度
    facet_min_mesh_y_velocity    网格 y 方向速度
    facet_min_mesh_z_velocity    网格 z 方向速度
    facet_min_nusselt_number    努塞尔数
    facet_min_orthogonal_quality    正交质量
    facet_min_partition_neighbors    分区邻居数
    facet_min_prandtl_number_eff    有效普朗特数
    facet_min_prandtl_number_lam    层流普朗特数
    facet_min_pressure    静压
    facet_min_pressure_coefficient    压力系数
    facet_min_pressure_hessian_indicator    压力 Hessian 指标
    facet_min_production_of_k    湍动能生成项
    facet_min_q_criterion    Q 涡判据
    facet_min_radial_coordinate    径向坐标
    facet_min_radial_velocity    径向速度
    facet_min_raw_q_criterion    原始 Q 涡判据
    facet_min_reference_temperature_at_y_plus    y+ 参考温度
    facet_min_rel_axial_velocity    相对轴向速度
    facet_min_rel_radial_velocity    相对径向速度
    facet_min_rel_tangential_velocity    相对切向速度
    facet_min_rel_total_enthalpy    相对总焓
    facet_min_rel_total_pressure    相对总压
    facet_min_rel_total_temperature    相对总温
    facet_min_rel_velocity_magnitude    相对速度大小
    facet_min_relative_velocity_angle    相对速度角
    facet_min_relative_x_velocity    相对 x 方向速度
    facet_min_relative_y_velocity    相对 y 方向速度
    facet_min_relative_z_velocity    相对 z 方向速度
    facet_min_rothalpy    转子焓
    facet_min_skin_friction_coef    壁面摩擦系数
    facet_min_smoothed_cell_refine_level    平滑单元加密级别
    facet_min_specific_diss_rate    比耗散率 ω
    facet_min_specific_heat_cp    定压比热 cp
    facet_min_stanton_number    斯坦顿数
    facet_min_strain_rate_mag    应变率大小
    facet_min_tangential_velocity    切向速度
    facet_min_temperature    静温
    facet_min_thermal_conductivity_eff    有效导热系数
    facet_min_thermal_conductivity_lam    层流导热系数
    facet_min_total_enthalpy    总焓
    facet_min_total_enthalpy_deviation    总焓偏差
    facet_min_total_energy    总能量
    facet_min_total_pressure    总压
    facet_min_total_temperature    总温
    facet_min_turb_diss_rate    湍流耗散率 ε
    facet_min_turb_intensity    湍流强度
    facet_min_turb_kinetic_energy    湍动能 k
    facet_min_turb_reynolds_number_rey    湍流雷诺数
    facet_min_velocity_angle    速度角
    facet_min_velocity_magnitude    速度大小
    facet_min_viscosity_eff    有效黏度
    facet_min_viscosity_lam    层流黏度
    facet_min_viscosity_ratio    湍流黏度比
    facet_min_viscosity_turb    湍流黏度
    facet_min_vorticity_mag    涡量大小
    facet_min_wall_adjacent_temperature    壁面相邻单元温度
    facet_min_wall_shear    壁面剪应力大小
    facet_min_wall_temp_thin    薄壁温度
    facet_min_wall_temperature    壁面温度
    facet_min_x_coordinate    x 坐标
    facet_min_x_face_area    面面积 x 分量
    facet_min_x_velocity    x 方向速度
    facet_min_x_vorticity    x 方向涡量
    facet_min_x_wall_shear    壁面剪应力 x 分量
    facet_min_y_coordinate    y 坐标
    facet_min_y_face_area    面面积 y 分量
    facet_min_y_plus    y+
    facet_min_y_star    y*
    facet_min_y_velocity    y 方向速度
    facet_min_y_vorticity    y 方向涡量
    facet_min_y_wall_shear    壁面剪应力 y 分量
    facet_min_z_coordinate    z 坐标
    facet_min_z_face_area    面面积 z 分量
    facet_min_z_velocity    z 方向速度
    facet_min_z_vorticity    z 方向涡量
    facet_min_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
facet_max（面心值最大值）
结果单位 = 场变量单位；共 133 个参数
------------------------------------------------------------------------------

    facet_max_abs_angular_coordinate    绝对角坐标
    facet_max_absolute_pressure    绝对压力
    facet_max_angular_coordinate    角坐标
    facet_max_anisotropic_adaption_cells    各向异性适应单元标记
    facet_max_aspect_ratio    长宽比
    facet_max_axial_coordinate    轴向坐标
    facet_max_axial_velocity    轴向速度
    facet_max_boundary_cell_dist    边界单元距离
    facet_max_boundary_layer_cells    边界层单元标记
    facet_max_boundary_normal_dist    边界法向距离
    facet_max_boundary_volume_dist    边界体积距离
    facet_max_cell_convective_courant_number    单元对流 Courant 数
    facet_max_cell_element_type    单元几何类型编号
    facet_max_cell_equiangle_skew    单元等角偏斜
    facet_max_cell_equivolume_skew    单元等体积偏斜
    facet_max_cell_id    单元 ID
    facet_max_cell_parent_index    父单元索引
    facet_max_cell_partition_active    分区活动标记
    facet_max_cell_partition_stored    分区存储标记
    facet_max_cell_refine_level    单元加密级别
    facet_max_cell_reynolds_number    单元雷诺数
    facet_max_cell_type    单元类型编号
    facet_max_cell_volume    单元体积
    facet_max_cell_volume_change    单元体积变化
    facet_max_cell_wall_distance    单元到壁面距离
    facet_max_cell_weight    单元权重
    facet_max_cell_zone    单元区域 ID
    facet_max_density    密度
    facet_max_density_all    密度（全部组分/相）
    facet_max_dp_dx    压力梯度 ∂p/∂x
    facet_max_dp_dy    压力梯度 ∂p/∂y
    facet_max_dp_dz    压力梯度 ∂p/∂z
    facet_max_dx_velocity_dx    速度梯度 ∂u/∂x
    facet_max_dx_velocity_dy    速度梯度 ∂u/∂y
    facet_max_dx_velocity_dz    速度梯度 ∂u/∂z
    facet_max_dy_velocity_dx    速度梯度 ∂v/∂x
    facet_max_dy_velocity_dy    速度梯度 ∂v/∂y
    facet_max_dy_velocity_dz    速度梯度 ∂v/∂z
    facet_max_dz_velocity_dx    速度梯度 ∂w/∂x
    facet_max_dz_velocity_dy    速度梯度 ∂w/∂y
    facet_max_dz_velocity_dz    速度梯度 ∂w/∂z
    facet_max_dynamic_pressure    动压
    facet_max_enthalpy    焓
    facet_max_entropy    熵
    facet_max_face_area_magnitude    面面积
    facet_max_face_handedness    面朝向标记
    facet_max_heat_flux    热流密度
    facet_max_heat_transfer_coef    传热系数
    facet_max_heat_transfer_coef_wall    壁面传热系数
    facet_max_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    facet_max_heat_transfer_coef_yplus    基于 y+ 的传热系数
    facet_max_helicity    螺旋度
    facet_max_interface_overlap_fraction    界面重叠分数
    facet_max_internal_energy    内能
    facet_max_lambda2_criterion    λ2 涡判据
    facet_max_mark_poor_elements    劣质单元标记
    facet_max_mass_imbalance    质量不平衡
    facet_max_mesh_x_velocity    网格 x 方向速度
    facet_max_mesh_y_velocity    网格 y 方向速度
    facet_max_mesh_z_velocity    网格 z 方向速度
    facet_max_nusselt_number    努塞尔数
    facet_max_orthogonal_quality    正交质量
    facet_max_partition_neighbors    分区邻居数
    facet_max_prandtl_number_eff    有效普朗特数
    facet_max_prandtl_number_lam    层流普朗特数
    facet_max_pressure    静压
    facet_max_pressure_coefficient    压力系数
    facet_max_pressure_hessian_indicator    压力 Hessian 指标
    facet_max_production_of_k    湍动能生成项
    facet_max_q_criterion    Q 涡判据
    facet_max_radial_coordinate    径向坐标
    facet_max_radial_velocity    径向速度
    facet_max_raw_q_criterion    原始 Q 涡判据
    facet_max_reference_temperature_at_y_plus    y+ 参考温度
    facet_max_rel_axial_velocity    相对轴向速度
    facet_max_rel_radial_velocity    相对径向速度
    facet_max_rel_tangential_velocity    相对切向速度
    facet_max_rel_total_enthalpy    相对总焓
    facet_max_rel_total_pressure    相对总压
    facet_max_rel_total_temperature    相对总温
    facet_max_rel_velocity_magnitude    相对速度大小
    facet_max_relative_velocity_angle    相对速度角
    facet_max_relative_x_velocity    相对 x 方向速度
    facet_max_relative_y_velocity    相对 y 方向速度
    facet_max_relative_z_velocity    相对 z 方向速度
    facet_max_rothalpy    转子焓
    facet_max_skin_friction_coef    壁面摩擦系数
    facet_max_smoothed_cell_refine_level    平滑单元加密级别
    facet_max_specific_diss_rate    比耗散率 ω
    facet_max_specific_heat_cp    定压比热 cp
    facet_max_stanton_number    斯坦顿数
    facet_max_strain_rate_mag    应变率大小
    facet_max_tangential_velocity    切向速度
    facet_max_temperature    静温
    facet_max_thermal_conductivity_eff    有效导热系数
    facet_max_thermal_conductivity_lam    层流导热系数
    facet_max_total_enthalpy    总焓
    facet_max_total_enthalpy_deviation    总焓偏差
    facet_max_total_energy    总能量
    facet_max_total_pressure    总压
    facet_max_total_temperature    总温
    facet_max_turb_diss_rate    湍流耗散率 ε
    facet_max_turb_intensity    湍流强度
    facet_max_turb_kinetic_energy    湍动能 k
    facet_max_turb_reynolds_number_rey    湍流雷诺数
    facet_max_velocity_angle    速度角
    facet_max_velocity_magnitude    速度大小
    facet_max_viscosity_eff    有效黏度
    facet_max_viscosity_lam    层流黏度
    facet_max_viscosity_ratio    湍流黏度比
    facet_max_viscosity_turb    湍流黏度
    facet_max_vorticity_mag    涡量大小
    facet_max_wall_adjacent_temperature    壁面相邻单元温度
    facet_max_wall_shear    壁面剪应力大小
    facet_max_wall_temp_thin    薄壁温度
    facet_max_wall_temperature    壁面温度
    facet_max_x_coordinate    x 坐标
    facet_max_x_face_area    面面积 x 分量
    facet_max_x_velocity    x 方向速度
    facet_max_x_vorticity    x 方向涡量
    facet_max_x_wall_shear    壁面剪应力 x 分量
    facet_max_y_coordinate    y 坐标
    facet_max_y_face_area    面面积 y 分量
    facet_max_y_plus    y+
    facet_max_y_star    y*
    facet_max_y_velocity    y 方向速度
    facet_max_y_vorticity    y 方向涡量
    facet_max_y_wall_shear    壁面剪应力 y 分量
    facet_max_z_coordinate    z 坐标
    facet_max_z_face_area    面面积 z 分量
    facet_max_z_velocity    z 方向速度
    facet_max_z_vorticity    z 方向涡量
    facet_max_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
vertex_min（节点值最小值）
结果单位 = 场变量单位；共 133 个参数
------------------------------------------------------------------------------

    vertex_min_abs_angular_coordinate    绝对角坐标
    vertex_min_absolute_pressure    绝对压力
    vertex_min_angular_coordinate    角坐标
    vertex_min_anisotropic_adaption_cells    各向异性适应单元标记
    vertex_min_aspect_ratio    长宽比
    vertex_min_axial_coordinate    轴向坐标
    vertex_min_axial_velocity    轴向速度
    vertex_min_boundary_cell_dist    边界单元距离
    vertex_min_boundary_layer_cells    边界层单元标记
    vertex_min_boundary_normal_dist    边界法向距离
    vertex_min_boundary_volume_dist    边界体积距离
    vertex_min_cell_convective_courant_number    单元对流 Courant 数
    vertex_min_cell_element_type    单元几何类型编号
    vertex_min_cell_equiangle_skew    单元等角偏斜
    vertex_min_cell_equivolume_skew    单元等体积偏斜
    vertex_min_cell_id    单元 ID
    vertex_min_cell_parent_index    父单元索引
    vertex_min_cell_partition_active    分区活动标记
    vertex_min_cell_partition_stored    分区存储标记
    vertex_min_cell_refine_level    单元加密级别
    vertex_min_cell_reynolds_number    单元雷诺数
    vertex_min_cell_type    单元类型编号
    vertex_min_cell_volume    单元体积
    vertex_min_cell_volume_change    单元体积变化
    vertex_min_cell_wall_distance    单元到壁面距离
    vertex_min_cell_weight    单元权重
    vertex_min_cell_zone    单元区域 ID
    vertex_min_density    密度
    vertex_min_density_all    密度（全部组分/相）
    vertex_min_dp_dx    压力梯度 ∂p/∂x
    vertex_min_dp_dy    压力梯度 ∂p/∂y
    vertex_min_dp_dz    压力梯度 ∂p/∂z
    vertex_min_dx_velocity_dx    速度梯度 ∂u/∂x
    vertex_min_dx_velocity_dy    速度梯度 ∂u/∂y
    vertex_min_dx_velocity_dz    速度梯度 ∂u/∂z
    vertex_min_dy_velocity_dx    速度梯度 ∂v/∂x
    vertex_min_dy_velocity_dy    速度梯度 ∂v/∂y
    vertex_min_dy_velocity_dz    速度梯度 ∂v/∂z
    vertex_min_dz_velocity_dx    速度梯度 ∂w/∂x
    vertex_min_dz_velocity_dy    速度梯度 ∂w/∂y
    vertex_min_dz_velocity_dz    速度梯度 ∂w/∂z
    vertex_min_dynamic_pressure    动压
    vertex_min_enthalpy    焓
    vertex_min_entropy    熵
    vertex_min_face_area_magnitude    面面积
    vertex_min_face_handedness    面朝向标记
    vertex_min_heat_flux    热流密度
    vertex_min_heat_transfer_coef    传热系数
    vertex_min_heat_transfer_coef_wall    壁面传热系数
    vertex_min_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    vertex_min_heat_transfer_coef_yplus    基于 y+ 的传热系数
    vertex_min_helicity    螺旋度
    vertex_min_interface_overlap_fraction    界面重叠分数
    vertex_min_internal_energy    内能
    vertex_min_lambda2_criterion    λ2 涡判据
    vertex_min_mark_poor_elements    劣质单元标记
    vertex_min_mass_imbalance    质量不平衡
    vertex_min_mesh_x_velocity    网格 x 方向速度
    vertex_min_mesh_y_velocity    网格 y 方向速度
    vertex_min_mesh_z_velocity    网格 z 方向速度
    vertex_min_nusselt_number    努塞尔数
    vertex_min_orthogonal_quality    正交质量
    vertex_min_partition_neighbors    分区邻居数
    vertex_min_prandtl_number_eff    有效普朗特数
    vertex_min_prandtl_number_lam    层流普朗特数
    vertex_min_pressure    静压
    vertex_min_pressure_coefficient    压力系数
    vertex_min_pressure_hessian_indicator    压力 Hessian 指标
    vertex_min_production_of_k    湍动能生成项
    vertex_min_q_criterion    Q 涡判据
    vertex_min_radial_coordinate    径向坐标
    vertex_min_radial_velocity    径向速度
    vertex_min_raw_q_criterion    原始 Q 涡判据
    vertex_min_reference_temperature_at_y_plus    y+ 参考温度
    vertex_min_rel_axial_velocity    相对轴向速度
    vertex_min_rel_radial_velocity    相对径向速度
    vertex_min_rel_tangential_velocity    相对切向速度
    vertex_min_rel_total_enthalpy    相对总焓
    vertex_min_rel_total_pressure    相对总压
    vertex_min_rel_total_temperature    相对总温
    vertex_min_rel_velocity_magnitude    相对速度大小
    vertex_min_relative_velocity_angle    相对速度角
    vertex_min_relative_x_velocity    相对 x 方向速度
    vertex_min_relative_y_velocity    相对 y 方向速度
    vertex_min_relative_z_velocity    相对 z 方向速度
    vertex_min_rothalpy    转子焓
    vertex_min_skin_friction_coef    壁面摩擦系数
    vertex_min_smoothed_cell_refine_level    平滑单元加密级别
    vertex_min_specific_diss_rate    比耗散率 ω
    vertex_min_specific_heat_cp    定压比热 cp
    vertex_min_stanton_number    斯坦顿数
    vertex_min_strain_rate_mag    应变率大小
    vertex_min_tangential_velocity    切向速度
    vertex_min_temperature    静温
    vertex_min_thermal_conductivity_eff    有效导热系数
    vertex_min_thermal_conductivity_lam    层流导热系数
    vertex_min_total_enthalpy    总焓
    vertex_min_total_enthalpy_deviation    总焓偏差
    vertex_min_total_energy    总能量
    vertex_min_total_pressure    总压
    vertex_min_total_temperature    总温
    vertex_min_turb_diss_rate    湍流耗散率 ε
    vertex_min_turb_intensity    湍流强度
    vertex_min_turb_kinetic_energy    湍动能 k
    vertex_min_turb_reynolds_number_rey    湍流雷诺数
    vertex_min_velocity_angle    速度角
    vertex_min_velocity_magnitude    速度大小
    vertex_min_viscosity_eff    有效黏度
    vertex_min_viscosity_lam    层流黏度
    vertex_min_viscosity_ratio    湍流黏度比
    vertex_min_viscosity_turb    湍流黏度
    vertex_min_vorticity_mag    涡量大小
    vertex_min_wall_adjacent_temperature    壁面相邻单元温度
    vertex_min_wall_shear    壁面剪应力大小
    vertex_min_wall_temp_thin    薄壁温度
    vertex_min_wall_temperature    壁面温度
    vertex_min_x_coordinate    x 坐标
    vertex_min_x_face_area    面面积 x 分量
    vertex_min_x_velocity    x 方向速度
    vertex_min_x_vorticity    x 方向涡量
    vertex_min_x_wall_shear    壁面剪应力 x 分量
    vertex_min_y_coordinate    y 坐标
    vertex_min_y_face_area    面面积 y 分量
    vertex_min_y_plus    y+
    vertex_min_y_star    y*
    vertex_min_y_velocity    y 方向速度
    vertex_min_y_vorticity    y 方向涡量
    vertex_min_y_wall_shear    壁面剪应力 y 分量
    vertex_min_z_coordinate    z 坐标
    vertex_min_z_face_area    面面积 z 分量
    vertex_min_z_velocity    z 方向速度
    vertex_min_z_vorticity    z 方向涡量
    vertex_min_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
vertex_max（节点值最大值）
结果单位 = 场变量单位；共 133 个参数
------------------------------------------------------------------------------

    vertex_max_abs_angular_coordinate    绝对角坐标
    vertex_max_absolute_pressure    绝对压力
    vertex_max_angular_coordinate    角坐标
    vertex_max_anisotropic_adaption_cells    各向异性适应单元标记
    vertex_max_aspect_ratio    长宽比
    vertex_max_axial_coordinate    轴向坐标
    vertex_max_axial_velocity    轴向速度
    vertex_max_boundary_cell_dist    边界单元距离
    vertex_max_boundary_layer_cells    边界层单元标记
    vertex_max_boundary_normal_dist    边界法向距离
    vertex_max_boundary_volume_dist    边界体积距离
    vertex_max_cell_convective_courant_number    单元对流 Courant 数
    vertex_max_cell_element_type    单元几何类型编号
    vertex_max_cell_equiangle_skew    单元等角偏斜
    vertex_max_cell_equivolume_skew    单元等体积偏斜
    vertex_max_cell_id    单元 ID
    vertex_max_cell_parent_index    父单元索引
    vertex_max_cell_partition_active    分区活动标记
    vertex_max_cell_partition_stored    分区存储标记
    vertex_max_cell_refine_level    单元加密级别
    vertex_max_cell_reynolds_number    单元雷诺数
    vertex_max_cell_type    单元类型编号
    vertex_max_cell_volume    单元体积
    vertex_max_cell_volume_change    单元体积变化
    vertex_max_cell_wall_distance    单元到壁面距离
    vertex_max_cell_weight    单元权重
    vertex_max_cell_zone    单元区域 ID
    vertex_max_density    密度
    vertex_max_density_all    密度（全部组分/相）
    vertex_max_dp_dx    压力梯度 ∂p/∂x
    vertex_max_dp_dy    压力梯度 ∂p/∂y
    vertex_max_dp_dz    压力梯度 ∂p/∂z
    vertex_max_dx_velocity_dx    速度梯度 ∂u/∂x
    vertex_max_dx_velocity_dy    速度梯度 ∂u/∂y
    vertex_max_dx_velocity_dz    速度梯度 ∂u/∂z
    vertex_max_dy_velocity_dx    速度梯度 ∂v/∂x
    vertex_max_dy_velocity_dy    速度梯度 ∂v/∂y
    vertex_max_dy_velocity_dz    速度梯度 ∂v/∂z
    vertex_max_dz_velocity_dx    速度梯度 ∂w/∂x
    vertex_max_dz_velocity_dy    速度梯度 ∂w/∂y
    vertex_max_dz_velocity_dz    速度梯度 ∂w/∂z
    vertex_max_dynamic_pressure    动压
    vertex_max_enthalpy    焓
    vertex_max_entropy    熵
    vertex_max_face_area_magnitude    面面积
    vertex_max_face_handedness    面朝向标记
    vertex_max_heat_flux    热流密度
    vertex_max_heat_transfer_coef    传热系数
    vertex_max_heat_transfer_coef_wall    壁面传热系数
    vertex_max_heat_transfer_coef_wall_adj    基于壁面相邻温度的传热系数
    vertex_max_heat_transfer_coef_yplus    基于 y+ 的传热系数
    vertex_max_helicity    螺旋度
    vertex_max_interface_overlap_fraction    界面重叠分数
    vertex_max_internal_energy    内能
    vertex_max_lambda2_criterion    λ2 涡判据
    vertex_max_mark_poor_elements    劣质单元标记
    vertex_max_mass_imbalance    质量不平衡
    vertex_max_mesh_x_velocity    网格 x 方向速度
    vertex_max_mesh_y_velocity    网格 y 方向速度
    vertex_max_mesh_z_velocity    网格 z 方向速度
    vertex_max_nusselt_number    努塞尔数
    vertex_max_orthogonal_quality    正交质量
    vertex_max_partition_neighbors    分区邻居数
    vertex_max_prandtl_number_eff    有效普朗特数
    vertex_max_prandtl_number_lam    层流普朗特数
    vertex_max_pressure    静压
    vertex_max_pressure_coefficient    压力系数
    vertex_max_pressure_hessian_indicator    压力 Hessian 指标
    vertex_max_production_of_k    湍动能生成项
    vertex_max_q_criterion    Q 涡判据
    vertex_max_radial_coordinate    径向坐标
    vertex_max_radial_velocity    径向速度
    vertex_max_raw_q_criterion    原始 Q 涡判据
    vertex_max_reference_temperature_at_y_plus    y+ 参考温度
    vertex_max_rel_axial_velocity    相对轴向速度
    vertex_max_rel_radial_velocity    相对径向速度
    vertex_max_rel_tangential_velocity    相对切向速度
    vertex_max_rel_total_enthalpy    相对总焓
    vertex_max_rel_total_pressure    相对总压
    vertex_max_rel_total_temperature    相对总温
    vertex_max_rel_velocity_magnitude    相对速度大小
    vertex_max_relative_velocity_angle    相对速度角
    vertex_max_relative_x_velocity    相对 x 方向速度
    vertex_max_relative_y_velocity    相对 y 方向速度
    vertex_max_relative_z_velocity    相对 z 方向速度
    vertex_max_rothalpy    转子焓
    vertex_max_skin_friction_coef    壁面摩擦系数
    vertex_max_smoothed_cell_refine_level    平滑单元加密级别
    vertex_max_specific_diss_rate    比耗散率 ω
    vertex_max_specific_heat_cp    定压比热 cp
    vertex_max_stanton_number    斯坦顿数
    vertex_max_strain_rate_mag    应变率大小
    vertex_max_tangential_velocity    切向速度
    vertex_max_temperature    静温
    vertex_max_thermal_conductivity_eff    有效导热系数
    vertex_max_thermal_conductivity_lam    层流导热系数
    vertex_max_total_enthalpy    总焓
    vertex_max_total_enthalpy_deviation    总焓偏差
    vertex_max_total_energy    总能量
    vertex_max_total_pressure    总压
    vertex_max_total_temperature    总温
    vertex_max_turb_diss_rate    湍流耗散率 ε
    vertex_max_turb_intensity    湍流强度
    vertex_max_turb_kinetic_energy    湍动能 k
    vertex_max_turb_reynolds_number_rey    湍流雷诺数
    vertex_max_velocity_angle    速度角
    vertex_max_velocity_magnitude    速度大小
    vertex_max_viscosity_eff    有效黏度
    vertex_max_viscosity_lam    层流黏度
    vertex_max_viscosity_ratio    湍流黏度比
    vertex_max_viscosity_turb    湍流黏度
    vertex_max_vorticity_mag    涡量大小
    vertex_max_wall_adjacent_temperature    壁面相邻单元温度
    vertex_max_wall_shear    壁面剪应力大小
    vertex_max_wall_temp_thin    薄壁温度
    vertex_max_wall_temperature    壁面温度
    vertex_max_x_coordinate    x 坐标
    vertex_max_x_face_area    面面积 x 分量
    vertex_max_x_velocity    x 方向速度
    vertex_max_x_vorticity    x 方向涡量
    vertex_max_x_wall_shear    壁面剪应力 x 分量
    vertex_max_y_coordinate    y 坐标
    vertex_max_y_face_area    面面积 y 分量
    vertex_max_y_plus    y+
    vertex_max_y_star    y*
    vertex_max_y_velocity    y 方向速度
    vertex_max_y_vorticity    y 方向涡量
    vertex_max_y_wall_shear    壁面剪应力 y 分量
    vertex_max_z_coordinate    z 坐标
    vertex_max_z_face_area    面面积 z 分量
    vertex_max_z_velocity    z 方向速度
    vertex_max_z_vorticity    z 方向涡量
    vertex_max_z_wall_shear    壁面剪应力 z 分量

------------------------------------------------------------------------------
flow_rate（通过面的质量流量；不需要场变量）
结果单位 kg/s；参数名就是 flow_rate，加场变量后缀不会改变计算结果
------------------------------------------------------------------------------

    flow_rate
        通过面的质量流量（kg/s）；outflow 面上表示出流比例

==============================================================================
五、无需场变量的参数（4 个）
==============================================================================

    area                面积（m²）
    mass_flow_rate      质量流量（kg/s）
    volume_flow_rate    体积流量（m³/s）
    flow_rate           质量流量（kg/s）；outflow 面为出流比例

禁止在本脚本中调用 launch_fluent()。
"""


def priority():
    """可选：数值越大越先执行；不需要时返回 0 或删除本函数。"""
    return 0


def read_face_values(velocity=None, pressure=None, temperature=None,
                     species=None, mass_flow_rate=None,
                     area_weighted_avg_pressure=None,
                     flow_time=None, iteration=None, time_step=None):
    """示例：把需要的参数写进签名即可，不需要的参数直接删掉。"""
    print("velocity =", velocity)
    print("pressure =", pressure)
    print("temperature =", temperature)
    print("species =", species)
    print("mass_flow_rate =", mass_flow_rate)
    print("area_weighted_avg_pressure =", area_weighted_avg_pressure)
    print("flow_time =", flow_time,
          "time_step =", time_step, "iteration =", iteration)
