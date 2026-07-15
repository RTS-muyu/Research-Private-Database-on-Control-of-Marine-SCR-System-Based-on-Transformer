#include "udf.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <float.h>

#ifdef _WIN32
#include <direct.h>
#define UDF_MKDIR(p)  _mkdir(p)
#else
#include <sys/stat.h>
#include <sys/types.h>
#define UDF_MKDIR(p)  mkdir(p, 0755)
#endif

real dynamic_input_change(real time);
real time_function(real time);

static void udf_ensure_dir(const char *dir)
{
    if (dir == NULL || dir[0] == '\0') return;
    char path[512];
    int i = 0;
    while (dir[i]) {
        path[i] = dir[i];
        if (dir[i] == '/' || dir[i] == '\\') {
            path[i + 1] = '\0';
            UDF_MKDIR(path);
        }
        i++;
    }
    UDF_MKDIR(dir);
}


#define faceone     203
#define facetwo    11780
#define facethree  12086
#define facefour   12041
#define facefive   11735
#define facesix      158

#define faceinput    89
#define faceoutput  105

#define MM_NO    30.0
#define MM_NO2   46.0
#define MM_NH3   17.0

#define SPE_NO     0
#define SPE_NO2    1
#define SPE_NH3    2

static char save_root[512] = "E:/cfd_try/data_get_one/data_get_one_keep/";


typedef struct Mynode
{
    real datakeep[15];
    struct Mynode *next;
} Mynode;

Mynode *face1_hashlist[4][36];
Mynode *face2_hashlist[4][36];
Mynode *face3_hashlist[4][36];
Mynode *face4_hashlist[4][36];
Mynode *face5_hashlist[4][36];
Mynode *face6_hashlist[4][36];


DEFINE_INIT(my_init_func, domain)
{
    FILE *debug_file = fopen("debug.txt", "w");
    if (debug_file != NULL)
    {
        fprintf(debug_file, "=== UDF INIT ===\n");
        fprintf(debug_file, "SAVE_PATH = [%s]\n", save_root);
#if PARALLEL
        fprintf(debug_file, "PARALLEL=1, myid=%d, RP_HOST=%d, RP_NODE=%d\n",
                myid, (int)RP_HOST, (int)RP_NODE);
#else
        fprintf(debug_file, "PARALLEL=0 (SERIAL)\n");
#endif
        fflush(debug_file);
        fclose(debug_file);
    }

    {
        char dir[512];
        udf_ensure_dir(save_root);
        sprintf(dir, "%soutput/", save_root);   udf_ensure_dir(dir);
        sprintf(dir, "%sface_1/", save_root);   udf_ensure_dir(dir);
        sprintf(dir, "%sface_2/", save_root);   udf_ensure_dir(dir);
        sprintf(dir, "%sface_3/", save_root);   udf_ensure_dir(dir);
        sprintf(dir, "%sface_4/", save_root);   udf_ensure_dir(dir);
        sprintf(dir, "%sface_5/", save_root);   udf_ensure_dir(dir);
        sprintf(dir, "%sface_6/", save_root);   udf_ensure_dir(dir);
    }

    Message0("UDF: data_get_udf.c loaded. Output dirs prepared.\n");
}

static void hashlist_init(Mynode *tbl[4][36])
{
    int jj, kk;
    for (jj = 0; jj < 4; jj++)
        for (kk = 0; kk < 36; kk++)
            tbl[jj][kk] = NULL;
}

static int compare_mynode(const void *a, const void *b)
{
    const real *A = (const real *)a;
    const real *B = (const real *)b;
    const real eps = 1e-6;

    if (fabs(A[5] - B[5]) > eps)
        return (A[5] < B[5]) ? -1 : 1;

    if (fabs(A[4] - B[4]) > eps)
        return (A[4] < B[4]) ? -1 : 1;

    for (int k = 0; k < 3; k++)
    {
        if (fabs(A[k] - B[k]) > eps)
            return (A[k] < B[k]) ? -1 : 1;
    }
    return 0;
}

static Mynode *creatnode(Mynode *input)
{
    Mynode *new_node = (Mynode *)malloc(sizeof(Mynode));
    if (new_node == NULL) return NULL;
    for (int i = 0; i < 15; i++) new_node->datakeep[i] = input->datakeep[i];
    new_node->next = NULL;
    return new_node;
}

static void addhead(Mynode **listhead, Mynode *newnode)
{
    newnode->next = *listhead;
    *listhead = newnode;
}

static int hashfaction(Mynode *tbl[4][36], Mynode *data)
{
    real x = data->datakeep[0];
    real y = data->datakeep[1];

    int jj = (int)x;
    if (jj < 0) jj = 0;
    if (jj > 3) jj = 3;

    int kk = (int)(y * 10.0);
    if (kk < 0) kk = 0;
    if (kk > 35) kk = 35;

    Mynode *cur = tbl[jj][kk];
    while (cur != NULL)
    {
        int same = 1;
        for (int k = 0; k < 3; k++)
            if (fabs(cur->datakeep[k] - data->datakeep[k]) > 1e-6)
            { same = 0; break; }
        if (same) return 0;
        cur = cur->next;
    }

    Mynode *new_node = creatnode(data);
    if (new_node == NULL) return -1;
    addhead(&(tbl[jj][kk]), new_node);
    return 1;
}

static void freelist(Mynode *tbl[4][36])
{
    for (int jj = 0; jj < 4; jj++)
    {
        for (int kk = 0; kk < 36; kk++)
        {
            Mynode *cur = tbl[jj][kk];
            while (cur != NULL)
            {
                Mynode *next = cur->next;
                free(cur);
                cur = next;
            }
            tbl[jj][kk] = NULL;
        }
    }
}


#define OUTPUT_DIR_NAME  "output/"
#define _MAX_NODE        64

/* ============================================================
 *  低内存流式 k 路归并工具
 *  常驻内存 ≈ _MAX_NODE * 15 * sizeof(double) ≈ 8KB
 * ============================================================ */
typedef struct {
    FILE  *fp;
    double cur[15];   /* 当前已缓存的一行 */
    int    has_next;  /* 是否仍有下一行可读 */
    int    rows_left; /* 本 face 在本文件里还剩多少行 */
} MergeSource;

/* 从文件中读入 1 行（15 个 double），失败或读完时 has_next=0 */
static int merge_read_row(MergeSource *ms)
{
    if (ms->fp == NULL || ms->rows_left <= 0) {
        ms->has_next = 0;
        return 0;
    }
    for (int d = 0; d < 15; d++) {
        if (fscanf(ms->fp, "%lf", &ms->cur[d]) != 1) {
            ms->has_next = 0;
            return 0;
        }
    }
    ms->rows_left--;
    ms->has_next = 1;
    return 1;
}

/* 排序 key: radius(c5) -> theta(c4) -> x/y/z(c0..c2)
 * 与 compare_mynode / 节点端 qsort 保持一致 */
static int merge_cmp(const double A[15], const double B[15])
{
    const double eps = 1e-6;
    if (fabs(A[5] - B[5]) > eps) return (A[5] < B[5]) ? -1 : 1;
    if (fabs(A[4] - B[4]) > eps) return (A[4] < B[4]) ? -1 : 1;
    for (int k = 0; k < 3; k++) {
        if (fabs(A[k] - B[k]) > eps) return (A[k] < B[k]) ? -1 : 1;
    }
    return 0;
}

/* 打开节点文件并跳过：头(1 个 int) + 6 个 face 计数 + 7 个浮点，
 * 以及 face_0 .. face_{face_idx-1} 的全部数据行。
 * 仅保留 face_idx 对应的数据行作为归并源。 */
static MergeSource ms_open_for_face(const char *nodefname, int face_idx)
{
    MergeSource ms;
    ms.fp = NULL;
    ms.has_next = 0;
    ms.rows_left = 0;
    for (int d = 0; d < 15; d++) ms.cur[d] = 0.0;

    FILE *fp = fopen(nodefname, "r");
    if (fp == NULL) return ms;

    int node_id;
    if (fscanf(fp, "%d", &node_id) != 1) { fclose(fp); return ms; }
    int lc[6];
    if (fscanf(fp, "%d%d%d%d%d%d",
               &lc[0], &lc[1], &lc[2], &lc[3], &lc[4], &lc[5]) != 6)
    { fclose(fp); return ms; }
    double dum[7];
    if (fscanf(fp, "%lf%lf%lf%lf%lf%lf%lf",
               &dum[0], &dum[1], &dum[2], &dum[3],
               &dum[4], &dum[5], &dum[6]) != 7)
    { fclose(fp); return ms; }

    /* 跳过 face_0 到 face_{face_idx-1} 的所有 double */
    long skip = 0;
    for (int fi = 0; fi < face_idx; fi++) skip += (long)lc[fi];
    skip *= 15;
    for (long i = 0; i < skip; i++) {
        double v;
        if (fscanf(fp, "%lf", &v) != 1) { fclose(fp); return ms; }
    }

    ms.fp        = fp;
    ms.rows_left = lc[face_idx];
    ms.has_next  = (lc[face_idx] > 0) ? 1 : 0;
    if (ms.rows_left > 0) merge_read_row(&ms);
    return ms;
}

static void ms_close(MergeSource *ms)
{
    if (ms && ms->fp) { fclose(ms->fp); ms->fp = NULL; }
    ms->has_next = 0;
    ms->rows_left = 0;
}

DEFINE_EXECUTE_AT_END(execute_at_end_function)
{
#if PARALLEL
    Message0("Step: flow_time=%.3f, myid=%d, host=%d, node=%d\n",
             CURRENT_TIME, myid, (int)RP_HOST, (int)RP_NODE);
#else
    Message0("Step started (serial)\n");
#endif

#if !RP_HOST
    {
        Domain *domain = Get_Domain(1);
        int facegroup[] = {faceone, facetwo, facethree,
                           facefour, facefive, facesix};

        Mynode *(*hashlist_tbl[6])[36] = {
            (Mynode *(*)[36])face1_hashlist,
            (Mynode *(*)[36])face2_hashlist,
            (Mynode *(*)[36])face3_hashlist,
            (Mynode *(*)[36])face4_hashlist,
            (Mynode *(*)[36])face5_hashlist,
            (Mynode *(*)[36])face6_hashlist,
        };
        for (int i = 0; i < 6; i++) hashlist_init(hashlist_tbl[i]);

        int  face_local_count[6] = {0, 0, 0, 0, 0, 0};
        real *face_flat[6]       = {NULL, NULL, NULL, NULL, NULL, NULL};

        
        for (int facenum = 0; facenum < 6; facenum++)
        {
            Thread *t = Lookup_Thread(domain, facegroup[facenum]);
            if (t == NULL)
            {
                Message("ERROR: facegroup[%d]=%d: Lookup_Thread returned NULL!\n",
                        facenum, facegroup[facenum]);
                continue;
            }
            Message("OK: facegroup[%d]=%d: starting face loop...\n",
                    facenum, facegroup[facenum]);

            face_t f;
            begin_f_loop(f, t)
            {
                cell_t  c0  = F_C0(f, t);
                Thread *tc0 = THREAD_T0(t);

                real x[ND_ND];
                F_CENTROID(x, f, t);

                real R     = C_R(c0, tc0);
                real Y_NO  = C_YI(c0, tc0, SPE_NO);
                real Y_NO2 = C_YI(c0, tc0, SPE_NO2);
                real Y_NH3 = C_YI(c0, tc0, SPE_NH3);
                real c_NO  = R * Y_NO  / MM_NO;
                real c_NO2 = R * Y_NO2 / MM_NO2;
                real c_NH3 = R * Y_NH3 / MM_NH3;
                real T     = C_T(c0, tc0);
                real flux  = fabs(F_FLUX(f, t));

                real theta  = atan2(x[1], x[0]);
                real radius = sqrt(x[0]*x[0] + x[1]*x[1]);

                Mynode data;
                data.datakeep[0]  = x[0];
                data.datakeep[1]  = x[1];
#if ND_ND > 2
                data.datakeep[2]  = x[2];
#else
                data.datakeep[2]  = 0.0;
#endif
                data.datakeep[3]  = T;
                data.datakeep[4]  = theta;
                data.datakeep[5]  = radius;
                data.datakeep[6]  = R;
                data.datakeep[7]  = Y_NO;
                data.datakeep[8]  = Y_NO2;
                data.datakeep[9]  = Y_NH3;
                data.datakeep[10] = c_NO;
                data.datakeep[11] = c_NO2;
                data.datakeep[12] = c_NH3;
                data.datakeep[13] = flux;
                data.datakeep[14] = 0.0;

                hashfaction(hashlist_tbl[facenum], &data);
            }
            end_f_loop(f, t)
        }

        
        real out_mass_flow = 0.0, out_NO_mass = 0.0;
        real out_NO2_mass = 0.0, out_NH3_mass = 0.0;
        {
            Thread *t_out = Lookup_Thread(domain, faceoutput);
            if (t_out == NULL)
                Message("WARNING: faceoutput ID=%d: Lookup_Thread returned NULL!\n",
                        faceoutput);
            else
            {
                int f_out_count = 0;
                face_t f_out;
                begin_f_loop(f_out, t_out)
                {
                    f_out_count++;
                    cell_t  c0  = F_C0(f_out, t_out);
                    Thread *tc0 = THREAD_T0(t_out);
                    real R     = C_R(c0, tc0);
                    real Y_NO  = C_YI(c0, tc0, SPE_NO);
                    real Y_NO2 = C_YI(c0, tc0, SPE_NO2);
                    real Y_NH3 = C_YI(c0, tc0, SPE_NH3);
                    real c_NO  = R * Y_NO  / MM_NO;
                    real c_NO2 = R * Y_NO2 / MM_NO2;
                    real c_NH3 = R * Y_NH3 / MM_NH3;
                    real flux  = fabs(F_FLUX(f_out, t_out));
                    out_mass_flow += flux;
                    out_NO_mass   += flux * c_NO;
                    out_NO2_mass  += flux * c_NO2;
                    out_NH3_mass  += flux * c_NH3;
                }
                end_f_loop(f_out, t_out)
                Message("  faceoutput ID=%d: faces=%d, out_mass_flow=%.6e\n",
                        faceoutput, f_out_count, out_mass_flow);
            }
        }

        
        real in_total_flux = 0.0;
        real in_no_flux    = 0.0;
        real in_nh3_flux   = 0.0;
        {
            Thread *t_in = Lookup_Thread(domain, faceinput);
            if (t_in == NULL)
                Message("WARNING: faceinput ID=%d: Lookup_Thread returned NULL!\n",
                        faceinput);
            else
            {
                int f_in_count = 0;
                face_t f_in;
                begin_f_loop(f_in, t_in)
                {
                    f_in_count++;
                    cell_t  c0  = F_C0(f_in, t_in);
                    Thread *tc0 = THREAD_T0(t_in);
                    real R     = C_R(c0, tc0);
                    real Y_NO  = C_YI(c0, tc0, SPE_NO);
                    real Y_NH3 = C_YI(c0, tc0, SPE_NH3);
                    real c_NO  = R * Y_NO  / MM_NO;
                    real c_NH3 = R * Y_NH3 / MM_NH3;
                    real flux  = fabs(F_FLUX(f_in, t_in));
                    in_total_flux += flux;
                    in_no_flux    += flux * c_NO;
                    in_nh3_flux   += flux * c_NH3;
                }
                end_f_loop(f_in, t_in)
                Message("  Node %d: faceinput ID=%d: faces=%d, total_flux=%.6e, "
                        "c_NO_avg=%.6e, c_NH3_avg=%.6e\n",
                        myid, faceinput, f_in_count, in_total_flux,
                        (in_total_flux > 1e-30) ? in_no_flux / in_total_flux : 0.0,
                        (in_total_flux > 1e-30) ? in_nh3_flux / in_total_flux : 0.0);
            }
        }

        
        for (int _fi = 0; _fi < 6; _fi++)
        {
            int total = 0;
            for (int jj = 0; jj < 4; jj++)
                for (int kk = 0; kk < 36; kk++)
                {
                    Mynode *p = hashlist_tbl[_fi][jj][kk];
                    while (p) { total++; p = p->next; }
                }
            face_local_count[_fi] = total;

            if (total == 0) { face_flat[_fi] = NULL; continue; }
            face_flat[_fi] = (real*)malloc(total * 15 * sizeof(real));
            if (face_flat[_fi] == NULL)
            {
                face_local_count[_fi] = 0;
                continue;
            }

            int idx = 0;
            for (int jj = 0; jj < 4; jj++)
                for (int kk = 0; kk < 36; kk++)
                {
                    Mynode *p = hashlist_tbl[_fi][jj][kk];
                    while (p != NULL)
                    {
                        for (int k = 0; k < 15; k++)
                            face_flat[_fi][idx * 15 + k] = p->datakeep[k];
                        idx++;
                        p = p->next;
                    }
                }
            if (face_flat[_fi] != NULL)
                qsort(face_flat[_fi], total, 15 * sizeof(real), compare_mynode);
        }

        
        {
            char tmpfname[512];
            int  my_id = myid;
            if (my_id < 0) my_id = 0;
            if (my_id >= _MAX_NODE) my_id = _MAX_NODE - 1;

            sprintf(tmpfname, "%s_udf_node_%04d.txt", save_root, my_id);
            remove(tmpfname);
            FILE *fp = fopen(tmpfname, "w");
            if (fp == NULL)
            {
                Message("CRITICAL: Node %d cannot write tmp file [%s]!\n",
                        my_id, tmpfname);
                sprintf(tmpfname, "./_udf_node_%04d.txt", my_id);
                fp = fopen(tmpfname, "w");
                if (fp == NULL)
                    Message("CRITICAL: Node %d cannot even write to current dir!\n",
                            my_id);
            }
            if (fp != NULL)
            {
                
                fprintf(fp, "%d\n", my_id);
                
                for (int _fi = 0; _fi < 6; _fi++)
                    fprintf(fp, "%d%s",
                            face_local_count[_fi],
                            (_fi < 5 ? "\t" : "\n"));
                
                fprintf(fp,
                        "%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\n",
                        out_mass_flow, out_NO_mass, out_NO2_mass, out_NH3_mass,
                        in_total_flux, in_no_flux, in_nh3_flux);

                Message("  Node %d: wrote _udf_node_%04d.txt, "
                        "face_local_count=[%d %d %d %d %d %d], "
                        "out_mass_flow=%.6e, in_total_flux=%.6e\n",
                        my_id, my_id,
                        face_local_count[0], face_local_count[1],
                        face_local_count[2], face_local_count[3],
                        face_local_count[4], face_local_count[5],
                        out_mass_flow, in_total_flux);

                
                for (int _fi = 0; _fi < 6; _fi++)
                {
                    int cnt = face_local_count[_fi];
                    real *src = face_flat[_fi];
                    if (cnt > 0 && src != NULL)
                        for (int r = 0; r < cnt; r++)
                            for (int d = 0; d < 15; d++)
                                fprintf(fp, "%.15e%s",
                                        src[r*15+d], (d < 14 ? "\t" : "\n"));
                }
                fflush(fp);
                fclose(fp);

                
                char donefname[512];
                sprintf(donefname, "%s_udf_node_%04d.done", save_root, my_id);
                remove(donefname);
                FILE *fp_done = fopen(donefname, "w");
                if (fp_done != NULL)
                {
                    fprintf(fp_done, "%d\n", my_id);
                    fflush(fp_done);
                    fclose(fp_done);
                }
            }
        }

        
        for (int i = 0; i < 6; i++) freelist(hashlist_tbl[i]);
        for (int _fi = 0; _fi < 6; _fi++)
            if (face_flat[_fi]) free(face_flat[_fi]);
    }
#endif  



#if !RP_NODE
    {
        /* 清理上一次的 .done 文件 */
        for (int _nid = 0; _nid < _MAX_NODE; _nid++) {
            char _donefname[512];
            sprintf(_donefname, "%s_udf_node_%04d.done", save_root, _nid);
            remove(_donefname);
        }

        /* 等待节点写出 .done 文件：
         *   - 要求 .done 数量连续 5 次保持不变（所有节点均已完成）
         *   - 至少等待 20 次探测（给 Node 1 这类大文件预留写入时间）
         */
        int _wait_count = 0, _done_found = 0, _stable_count = 0, _last_found = -1;
        while (_wait_count < 300) {
            _done_found = 0;
            for (int _nid = 0; _nid < _MAX_NODE; _nid++) {
                char _donefname[512];
                sprintf(_donefname, "%s_udf_node_%04d.done", save_root, _nid);
                FILE *_fp_done = fopen(_donefname, "r");
                if (_fp_done != NULL) { fclose(_fp_done); _done_found++; }
            }
            if (_done_found > 0 && _done_found == _last_found) {
                _stable_count++;
                if (_stable_count >= 5 && _wait_count >= 20) break;
            } else {
                _stable_count = 0;
                _last_found = _done_found;
            }
            { volatile int _k = 0; for (int _j = 0; _j < 200000; _j++) _k++; }
            _wait_count++;
        }
        Message("[Host] polled .done files: found=%d (wait=%d, stable=%d)\n",
                _done_found, _wait_count, _stable_count);

        /* ============================================================
         *  PASS 1：只读元信息（节点ID + 6 个 face 计数 + 7 个标量）
         *  得到每个 face 的总行数，以及流量/标量合计。
         *  此处不再分配任何 face 数据行的大数组。
         * ============================================================ */
        int  face_total_count[6] = {0, 0, 0, 0, 0, 0};
        int  face_node_count[6][_MAX_NODE];
        real sum_mass_flow = 0.0, sum_NO = 0.0, sum_NO2 = 0.0, sum_NH3 = 0.0;
        real sum_in_total  = 0.0, sum_in_no = 0.0, sum_in_nh3 = 0.0;
        int  nodes_found = 0;

        for (int i = 0; i < 6; i++)
            for (int j = 0; j < _MAX_NODE; j++) face_node_count[i][j] = 0;

        for (int nid = 0; nid < _MAX_NODE; nid++) {
            char tmpfname[512];
            sprintf(tmpfname, "%s_udf_node_%04d.txt", save_root, nid);
            FILE *fp = fopen(tmpfname, "r");
            if (fp == NULL) continue;
            nodes_found++;

            int   read_node_id;
            int   lc[6];
            double lm, lno, lno2, lnh3, lit, lin, lnh;
            char  linebuf[2048];

            /* 逐行读取，对 tab/空白 分隔都健壮 */
            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { fclose(fp); continue; }
            if (sscanf(linebuf, "%d", &read_node_id) != 1)
            { fclose(fp); continue; }

            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { fclose(fp); continue; }
            if (sscanf(linebuf, "%d%d%d%d%d%d",
                       &lc[0], &lc[1], &lc[2], &lc[3], &lc[4], &lc[5]) != 6)
            { fclose(fp); continue; }

            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { fclose(fp); continue; }
            if (sscanf(linebuf, "%lf%lf%lf%lf%lf%lf%lf",
                       &lm, &lno, &lno2, &lnh3, &lit, &lin, &lnh) != 7)
            { fclose(fp); continue; }
            fclose(fp);

            for (int fi = 0; fi < 6; fi++) {
                face_total_count[fi]  += lc[fi];
                face_node_count[fi][nid] = lc[fi];
            }
            sum_mass_flow += lm;
            sum_NO        += lno;
            sum_NO2       += lno2;
            sum_NH3       += lnh3;
            sum_in_total  += lit;
            sum_in_no     += lin;
            sum_in_nh3    += lnh;
        }

        real final_input_no_v  = 0.0;
        real final_input_nh3_v = 0.0;
        if (sum_in_total > 1e-30) {
            final_input_no_v  = sum_in_no  / sum_in_total;
            final_input_nh3_v = sum_in_nh3 / sum_in_total;
        }
        Message("[Host] merged %d node files, "
                "face_total_count=[%d %d %d %d %d %d]\n",
                nodes_found,
                face_total_count[0], face_total_count[1], face_total_count[2],
                face_total_count[3], face_total_count[4], face_total_count[5]);
        Message("[Host] out_mass_flow=%.6e, inlet Y_NO=%.6e, Y_NH3=%.6e\n",
                sum_mass_flow, final_input_no_v, final_input_nh3_v);

        /* ============================================================
         *  写出 output/time_*.xls （整体标量摘要，不需要大数据）
         * ============================================================ */
        real time_step = CURRENT_TIME;
        char filename[512];
        sprintf(filename, "%s%stime_%.1f.xls", save_root, OUTPUT_DIR_NAME, time_step);
        FILE *fout = fopen(filename, "w");
        if (fout == NULL) {
            Message("[Host] FAIL to open %s\n", filename);
        } else {
            fprintf(fout,
                    "time\tmass_flow\tMassAvg_NO\tMassAvg_NO2\tMassAvg_NH3"
                    "\tinlet_NO_Y\tinlet_NH3_Y\n");
            real avg_NO = 0.0, avg_NO2 = 0.0, avg_NH3 = 0.0;
            if (sum_mass_flow > 1e-30) {
                avg_NO  = sum_NO  / sum_mass_flow;
                avg_NO2 = sum_NO2 / sum_mass_flow;
                avg_NH3 = sum_NH3 / sum_mass_flow;
            }
            fprintf(fout, "%.3f\t%.6e\t%.6e\t%.6e\t%.6e\t%.6e\t%.6e\n",
                    time_step, sum_mass_flow,
                    avg_NO, avg_NO2, avg_NH3,
                    final_input_no_v, final_input_nh3_v);
            fflush(fout); fclose(fout);
            Message("[Host] wrote %s\n", filename);
        }

        /* ============================================================
         *  PASS 2：对每个 face 独立进行 k 路归并 + 流式去重 + 流式写出
         *  - 对每个 face 打开 _MAX_NODE(=64) 个文件句柄
         *  - 每个句柄只缓存 "当前一行" (15 个 double)
         *  - 线性扫描选出当前最小行（k<=64，O(k) 可接受）
         *  - 写出时与上一行比较，x/y/z 相同则跳过 (去重)
         *  - 处理完该 face 后关闭所有句柄，再处理下一 face
         *  常驻内存 = _MAX_NODE * 15 * sizeof(double) ≈ 8KB
         * ============================================================ */
        const char *subfilename[] = {"face_1/", "face_2/", "face_3/",
                                      "face_4/", "face_5/", "face_6/"};

        for (int _fi = 0; _fi < 6; _fi++) {
            sprintf(filename, "%s%stime_%.1f.xls",
                    save_root, subfilename[_fi], time_step);
            FILE *fface = fopen(filename, "w");
            if (fface == NULL) {
                Message("[Host] FAIL to open %s\n", filename);
                continue;
            }
            fprintf(fface,
                    "x\ty\tz\tT\ttheta\tradius\t"
                    "rho\tY_NO\tY_NO2\tY_NH3\t"
                    "c_NO\tc_NO2\tc_NH3\tflux\treserved\n");

            /* --- 为该 face 打开 _MAX_NODE 个输入流 --- */
            MergeSource ms[_MAX_NODE];
            int active_idx[_MAX_NODE];
            int active_n = 0;

            for (int i = 0; i < _MAX_NODE; i++) {
                ms[i].fp = NULL;
                ms[i].has_next = 0;
                ms[i].rows_left = 0;
                for (int d = 0; d < 15; d++) ms[i].cur[d] = 0.0;
            }
            /* 独立尝试打开所有节点文件（不再依赖 PASS1 解析结果）
             * 即使 PASS1 解析异常，数据归并仍不受影响 */
            for (int nid = 0; nid < _MAX_NODE; nid++) {
                char nodefname[512];
                sprintf(nodefname, "%s_udf_node_%04d.txt", save_root, nid);
                ms[nid] = ms_open_for_face(nodefname, _fi);
                if (ms[nid].fp != NULL) active_idx[active_n++] = nid;
            }

            /* --- k 路归并 + 相邻去重 --- */
            long written = 0;
            double prev[15];
            int have_prev = 0;

            while (1) {
                /* 线性扫描：找当前最小行的节点 */
                int min_nid = -1;
                for (int k = 0; k < active_n; k++) {
                    int nid = active_idx[k];
                    if (!ms[nid].has_next) continue;
                    if (min_nid < 0) { min_nid = nid; continue; }
                    if (merge_cmp(ms[nid].cur, ms[min_nid].cur) < 0)
                        min_nid = nid;
                }
                if (min_nid < 0) break;  /* 所有源读完 */

                /* 去重：与上一行比较 x/y/z (前 3 列) */
                const double eps = 1e-6;
                int dup = 0;
                if (have_prev) {
                    dup = 1;
                    for (int d = 0; d < 3; d++) {
                        if (fabs(prev[d] - ms[min_nid].cur[d]) > eps)
                        { dup = 0; break; }
                    }
                }
                if (!dup) {
                    for (int d = 0; d < 15; d++) prev[d] = ms[min_nid].cur[d];
                    have_prev = 1;
                    for (int d = 0; d < 15; d++) {
                        fprintf(fface, "%.6e%s",
                                ms[min_nid].cur[d],
                                (d < 14 ? "\t" : "\n"));
                    }
                    written++;
                }
                /* 该路前进一行 */
                merge_read_row(&ms[min_nid]);
            }

            /* 关闭该 face 的所有句柄 */
            for (int k = 0; k < active_n; k++)
                ms_close(&ms[active_idx[k]]);

            fflush(fface);
            fclose(fface);
            Message("[Host] wrote %s (written=%ld rows, raw_total=%d)\n",
                    filename, written, face_total_count[_fi]);
        }

        /* 所有 face 都写完后，删除节点临时文件 */
        for (int nid = 0; nid < _MAX_NODE; nid++) {
            char tmpfname[512];
            sprintf(tmpfname, "%s_udf_node_%04d.txt", save_root, nid);
            remove(tmpfname);
        }
    }
#endif

    Message0("[Host] done. time=%.1f, output under: %s\n",
             CURRENT_TIME, save_root);
}

DEFINE_PROFILE(dynamic_input_vel, t, i)
{
    if (t == NULL) return;
    real v_input = 0.0;
    if (CURRENT_TIME >= 0.0 && CURRENT_TIME < 5.0)
        v_input = 0.0;

    if (CURRENT_TIME >= 5.0)
    {
        v_input = dynamic_input_change(CURRENT_TIME);
    }
    face_t f;
    real x[ND_ND]; // 存储面质心坐标
    begin_f_loop(f, t) // 遍历该速度入口所有边界面
    {
        if (i == 0)
        {
            F_PROFILE(f, t, i) = (real)v_input;
        }else{
            F_PROFILE(f, t, i) = 0.0;
        }
    }
    end_f_loop(f, t)
}

DEFINE_PROFILE(dynamic_input_nh3, t, i)
{
    if (t == NULL) return;
    real nh3_input = 16.50;

    face_t f;
    real x[ND_ND];
    begin_f_loop(f, t)
    {
        if (i == 0)
        {
            F_PROFILE(f, t, i) = (real)nh3_input;
        }else{
            F_PROFILE(f, t, i) = 0.0;
        }
    }
    end_f_loop(f, t)
}

real dynamic_input_change(real time)
{
    real v_in = 0.0;
    v_in = time_function(time) * 13 + 19;
    return v_in;
}

real time_function(real time)
{
    real PI = 3.14159265358979323846;
    return sin(time * PI * 2.0);
}





