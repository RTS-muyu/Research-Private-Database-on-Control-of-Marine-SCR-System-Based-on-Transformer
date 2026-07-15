# 介绍
## data_get_udf前缀
适用于FLUENT中6个内部面（face_1 ~ face_6）和一个输出面（output）的情况，针对 face_1 ~ face_6 分别获取每一个面的每一个网格的数据，并存放在xls文件中。
文件结构如下：
```markdown
数据存储文件夹
----face_1
    ----time_0.1.xls
    ----time_0.2.xls
    ...
----face_2
----face_3
----face_4
----face_5
----face_6
----output
```
