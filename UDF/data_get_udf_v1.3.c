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


#define faceone    17179
#define facetwo    17540
#define facethree  17495
#define facefour   17450
#define facefive   17238
#define facesix    288

#define faceinput  220
#define faceoutput 235

#define MM_NO    30.0
#define MM_NO2   46.0
#define MM_NH3   17.0

#define SPE_NO     2
#define SPE_NO2    3
#define SPE_NH3    5

#define R_UNIV   8314.0      /* ͨ�����峣�� J/(kmol��K) */

real input_vel = 0.0;
real input_nh3_vel = 0.0;
/* ================= CSV ���ݶ�ȡ��ر��� ================= */
static FILE *csv_fp     = NULL;  /* data.csv �ļ�ָ�� */
static int   csv_line   = 0;     /* ��ǰ�Ѷ�ȡ������ */
static int   csv_opened = 0;     /* �Ƿ��Ѵ� data.csv: 0=δ�� 1=�Ѵ� */
static char  csv_path[512] = "E:/cfd_try/data_get_one/data_get_one_keep/data.csv";
/* ============================================================== */

static char save_root[512] = "E:/cfd_try/data_get_one/data_get_one_keep/";


typedef struct Mynode
{
    real datakeep[16];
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

    /* ============== �� data.csv ����ȡ��ʼ�ٶ� ============== */
    csv_fp = fopen(csv_path, "r");
    if (csv_fp == NULL)
    {
        csv_opened = 0;
        Message0("*** WARNING ***: Cannot open data.csv at: %s\n", csv_path);
        Message0("                    input_vel will remain at default value.\n");
        input_vel = 0.0;
    }
    else
    {
        csv_opened = 1;
        char linebuf[512];

        /* --- ������ͷ�� "Time (s),Velocity (m/s)" --- */
        if (fgets(linebuf, sizeof(linebuf), csv_fp) != NULL)
        {
            Message0("UDF: data.csv opened. Header skipped: %s", linebuf);
        }

        /* --- ��ȡ��һ������: t=0.0s ���ٶ�ֵ --- */
        if (fgets(linebuf, sizeof(linebuf), csv_fp) != NULL)
        {
            double t_read, v_read;
            if (sscanf(linebuf, "%lf,%lf", &t_read, &v_read) == 2)
            {
                input_vel = (real)v_read;
                csv_line  = 1;
                Message0("UDF: Line 1 read: t=%.2f s, vel=%.3f m/s\n",
                         t_read, v_read);
            }
            else
            {
                Message0("UDF: Line 1 parse failed, using input_vel=0.0\n");
                input_vel = 0.0;
            }
        }
    }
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

    if (fabs(A[4] - B[4]) > eps)
        return (A[4] < B[4]) ? -1 : 1;

    if (fabs(A[3] - B[3]) > eps)
        return (A[3] < B[3]) ? -1 : 1;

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
    for (int i = 0; i < 16; i++) new_node->datakeep[i] = input->datakeep[i];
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
 *  MergeSource �ṹ��: ���� k ·�鲢����
 *  �ڴ�ռ��: _MAX_NODE * 16 * sizeof(double) �� 10KB
 * ============================================================ */
typedef struct {
    FILE  *fp;
    double cur[16];   /* ��ǰ��ȡ��һ������ */
    int    has_next;  /* �Ƿ�����һ�пɶ� */
    int    rows_left; /* �� face ʣ�����ȡ������ */
} MergeSource;

/* ���ļ���ȡһ��(16��double)������������ has_next=0 */
static int merge_read_row(MergeSource *ms)
{
    if (ms->fp == NULL || ms->rows_left <= 0) {
        ms->has_next = 0;
        return 0;
    }
    for (int d = 0; d < 16; d++) {
        if (fscanf(ms->fp, "%lf", &ms->cur[d]) != 1) {
            ms->has_next = 0;
            return 0;
        }
    }
    ms->rows_left--;
    ms->has_next = 1;
    return 1;
}

/* ���� key: radius(c4) -> theta(c3) -> x/y/z(c0..c2)
 * �� compare_mynode / ԭ qsort �������һ�� */
static int merge_cmp(const double A[16], const double B[16])
{
    const double eps = 1e-6;
    if (fabs(A[4] - B[4]) > eps) return (A[4] < B[4]) ? -1 : 1;
    if (fabs(A[3] - B[3]) > eps) return (A[3] < B[3]) ? -1 : 1;
    for (int k = 0; k < 3; k++) {
        if (fabs(A[k] - B[k]) > eps) return (A[k] < B[k]) ? -1 : 1;
    }
    return 0;
}

/* �򿪽ڵ��ļ�����λ��ָ�� face �����ݶ�
 * �ļ���ʽ: (1��int�ڵ�ID) + 6��face���� + 8������ֵ
 * ���� face_0 .. face_{face_idx-1} ��������
 * ����ָ�� face_idx ���ݵ� MergeSource �鲢Դ */
static MergeSource ms_open_for_face(const char *nodefname, int face_idx)
{
    MergeSource ms;
    ms.fp = NULL;
    ms.has_next = 0;
    ms.rows_left = 0;
    for (int d = 0; d < 16; d++) ms.cur[d] = 0.0;

    FILE *fp = fopen(nodefname, "r");
    if (fp == NULL) return ms;

    int node_id;
    if (fscanf(fp, "%d", &node_id) != 1)
    { Message("[Host] PASS2: %s: fscanf(node_id) failed\n", nodefname); fclose(fp); return ms; }
    int lc[6];
    if (fscanf(fp, "%d%d%d%d%d%d",
               &lc[0], &lc[1], &lc[2], &lc[3], &lc[4], &lc[5]) != 6)
    { Message("[Host] PASS2: %s: fscanf(lc) failed\n", nodefname); fclose(fp); return ms; }
    double dum[8];
    if (fscanf(fp, "%lf%lf%lf%lf%lf%lf%lf%lf",
               &dum[0], &dum[1], &dum[2], &dum[3],
               &dum[4], &dum[5], &dum[6], &dum[7]) != 8)
    { Message("[Host] PASS2: %s: fscanf(summary) failed\n", nodefname); fclose(fp); return ms; }

    /* ���� face_0 �� face_{face_idx-1} ������ double ���� */
    long skip = 0;
    for (int fi = 0; fi < face_idx; fi++) skip += (long)lc[fi];
    skip *= 16;
    for (long i = 0; i < skip; i++) {
        double v;
        if (fscanf(fp, "%lf", &v) != 1) {
            Message("[Host] PASS2: %s: skip failed at i=%ld/%ld (face_idx=%d)\n",
                    nodefname, i, skip, face_idx);
            fclose(fp); return ms;
        }
    }

    /* --- DIAG: verify total doubles in file match header --- */
    {
        long total_expected = 0;
        for (int fi = face_idx; fi < 6; fi++) total_expected += (long)lc[fi] * 16;
        long pos_before = ftell(fp);
        long total_actual = 0;
        double vtmp;
        while (fscanf(fp, "%lf", &vtmp) == 1) total_actual++;
        fseek(fp, pos_before, SEEK_SET);

        if (total_actual != total_expected) {
            Message("[DIAG] Node %d file %s: MISMATCH! "
                    "expected=%ld doubles, actual=%ld doubles "
                    "(lc=[%d,%d,%d,%d,%d,%d])\n",
                    node_id, nodefname,
                    total_expected, total_actual,
                    lc[0], lc[1], lc[2], lc[3], lc[4], lc[5]);
        } else {
            Message("[DIAG] Node %d file %s: OK, %ld doubles match "
                    "(lc=[%d,%d,%d,%d,%d,%d])\n",
                    node_id, nodefname,
                    total_expected,
                    lc[0], lc[1], lc[2], lc[3], lc[4], lc[5]);
        }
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


    /* ============ ��ȡ data.csv ��һ�и�������ٶ� ============ */
    /* ֻ�� host �����ж�ȡ�������ڵ㾺�� */
#if !RP_NODE
    if (csv_opened && csv_fp != NULL)
    {
        char linebuf[512];
        if (fgets(linebuf, sizeof(linebuf), csv_fp) != NULL)
        {
            double t_read, v_read;
            if (sscanf(linebuf, "%lf,%lf", &t_read, &v_read) == 2)
            {
                input_vel = (real)v_read;
                csv_line++;
                Message0("UDF: data.csv line %d -> t=%.2f s, vel=%.3f m/s\n",
                         csv_line, t_read, v_read);
            }
            else
            {
                /* ����������������Ӱ�쵱ǰ input_vel ֵ */
                Message0("UDF: data.csv line parse skipped (non-numeric)\n");
            }
        }
        else
        {
            /* �ļ���ȡ��ϣ��ر��ļ����������� input_vel */
            fclose(csv_fp);
            csv_fp     = NULL;
            csv_opened = 0;
            Message0("UDF: data.csv EOF reached. input_vel kept at last value=%.3f\n",
                     input_vel);
        }
    }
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

        /* --- face_1 �� PPM Ũ�ȼ�Ȩƽ��(�������) --- */
        real f1_in_total_flux = 0.0;
        real f1_in_ppm_no_flux  = 0.0;
        real f1_in_ppm_no2_flux = 0.0;
        real f1_in_ppm_nh3_flux = 0.0;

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

                real rho   = C_R(c0, tc0);
                real P_abs = C_P(c0, tc0) + RP_Get_Real("operating-pressure");
                real Y_NO  = C_YI(c0, tc0, SPE_NO);
                real Y_NO2 = C_YI(c0, tc0, SPE_NO2);
                real Y_NH3 = C_YI(c0, tc0, SPE_NH3);
                real T     = C_T(c0, tc0);
                real v_x   = C_U(c0, tc0);
                real v_y   = C_V(c0, tc0);
                real v_z   = C_W(c0, tc0);
                real flux  = fabs(F_FLUX(f, t));

                /* --- ���� PPM Ũ��(Ħ������ �� 1e6)
                 *   ע��: C_P���ر�ѹ����Ӳ���ѹ���õ�����ѹ��
                 *   ���Ũ��: c_i = rho * Y_i / MM_i        (kmol/m3)
                 *   ��Ũ��:   c_total = P_abs / (R_univ * T)   (kmol/m3)
                 *   Ħ������: X_i = c_i / c_total
                 *   ppm_i = X_i * 1e6
                 *         = rho * Y_i * R_univ * T / (MM_i * P_abs) * 1e6
                 */
                real Pt = (P_abs > 1.0) ? P_abs : 1.0;
                real factor = R_UNIV * T / Pt * 1.0e6;
                real ppm_NO  = rho * Y_NO  / MM_NO  * factor;
                real ppm_NO2 = rho * Y_NO2 / MM_NO2 * factor;
                real ppm_NH3 = rho * Y_NH3 / MM_NH3 * factor;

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
                data.datakeep[3]  = theta;
                data.datakeep[4]  = radius;
                data.datakeep[5]  = T;
                data.datakeep[6]  = P_abs;
                data.datakeep[7]  = rho;
                data.datakeep[8]  = v_x;
                data.datakeep[9]  = v_y;
                data.datakeep[10] = v_z;
                data.datakeep[11] = ppm_NO;
                data.datakeep[12] = ppm_NO2;
                data.datakeep[13] = ppm_NH3;
                data.datakeep[14] = flux;
                data.datakeep[15] = 0.0;

                /* --- �� face_1 ����������Ȩƽ�� PPM Ũ�� --- */
                if (facenum == 0)
                {
                    f1_in_total_flux += flux;
                    f1_in_ppm_no_flux  += flux * ppm_NO;
                    f1_in_ppm_no2_flux += flux * ppm_NO2;
                    f1_in_ppm_nh3_flux += flux * ppm_NH3;
                }

                hashfaction(hashlist_tbl[facenum], &data);
            }
            end_f_loop(f, t)
        }

        
        real out_mass_flow = 0.0;
        real out_ppm_no_flux  = 0.0;
        real out_ppm_no2_flux = 0.0;
        real out_ppm_nh3_flux = 0.0;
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
                    real rho   = C_R(c0, tc0);
                    real P_abs = C_P(c0, tc0) + RP_Get_Real("operating-pressure");
                    real T     = C_T(c0, tc0);
                    real Y_NO  = C_YI(c0, tc0, SPE_NO);
                    real Y_NO2 = C_YI(c0, tc0, SPE_NO2);
                    real Y_NH3 = C_YI(c0, tc0, SPE_NH3);
                    real flux  = fabs(F_FLUX(f_out, t_out));

                    real Pt = (P_abs > 1.0) ? P_abs : 1.0;
                    real factor = R_UNIV * T / Pt * 1.0e6;
                    real ppm_NO  = rho * Y_NO  / MM_NO  * factor;
                    real ppm_NO2 = rho * Y_NO2 / MM_NO2 * factor;
                    real ppm_NH3 = rho * Y_NH3 / MM_NH3 * factor;

                    out_mass_flow    += flux;
                    out_ppm_no_flux  += flux * ppm_NO;
                    out_ppm_no2_flux += flux * ppm_NO2;
                    out_ppm_nh3_flux += flux * ppm_NH3;
                }
                end_f_loop(f_out, t_out)
                Message("  faceoutput ID=%d: faces=%d, out_mass_flow=%.6e, "
                        "out_ppm_NO=%.3f, out_ppm_NO2=%.3f, out_ppm_NH3=%.3f\n",
                        faceoutput, f_out_count, out_mass_flow,
                        (out_mass_flow > 1e-30) ? out_ppm_no_flux / out_mass_flow : 0.0,
                        (out_mass_flow > 1e-30) ? out_ppm_no2_flux / out_mass_flow : 0.0,
                        (out_mass_flow > 1e-30) ? out_ppm_nh3_flux / out_mass_flow : 0.0);
            }
        }

        /* --- ��� face_1 ��� PPM Ũ�ȵ���־ --- */
        Message("  Node %d: face_1: total_flux=%.6e, "
                "in_ppm_NO=%.3f, in_ppm_NO2=%.3f, in_ppm_NH3=%.3f\n",
                myid, f1_in_total_flux,
                (f1_in_total_flux > 1e-30) ? f1_in_ppm_no_flux  / f1_in_total_flux : 0.0,
                (f1_in_total_flux > 1e-30) ? f1_in_ppm_no2_flux / f1_in_total_flux : 0.0,
                (f1_in_total_flux > 1e-30) ? f1_in_ppm_nh3_flux / f1_in_total_flux : 0.0);

        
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
            face_flat[_fi] = (real*)malloc(total * 16 * sizeof(real));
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
                        for (int k = 0; k < 16; k++)
                            face_flat[_fi][idx * 16 + k] = p->datakeep[k];
                        idx++;
                        p = p->next;
                    }
                }
            if (face_flat[_fi] != NULL)
                qsort(face_flat[_fi], total, 16 * sizeof(real), compare_mynode);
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
                /* д�ڵ�ID */
                fprintf(fp, "%d\n", my_id);
                /* д6��face�ļ��� */
                for (int _fi = 0; _fi < 6; _fi++)
                    fprintf(fp, "%d%s",
                            face_local_count[_fi],
                            (_fi < 5 ? "\t" : "\n"));
                /* д8������ֵ: out��������+3��out���ͨ��, in������+3��in���ͨ�� */
                fprintf(fp,
                        "%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\n",
                        out_mass_flow, out_ppm_no_flux, out_ppm_no2_flux, out_ppm_nh3_flux,
                        f1_in_total_flux, f1_in_ppm_no_flux, f1_in_ppm_no2_flux, f1_in_ppm_nh3_flux);

                Message("  Node %d: wrote _udf_node_%04d.txt, "
                        "face_local_count=[%d %d %d %d %d %d], "
                        "out_mass_flow=%.6e, f1_in_total_flux=%.6e\n",
                        my_id, my_id,
                        face_local_count[0], face_local_count[1],
                        face_local_count[2], face_local_count[3],
                        face_local_count[4], face_local_count[5],
                        out_mass_flow, f1_in_total_flux);

                /* ����д��6��face������ */
                for (int _fi = 0; _fi < 6; _fi++)
                {
                    int cnt = face_local_count[_fi];
                    real *src = face_flat[_fi];
                    if (cnt > 0 && src != NULL)
                        for (int r = 0; r < cnt; r++)
                            for (int d = 0; d < 16; d++)
                                fprintf(fp, "%.15e%s",
                                        src[r*16+d], (d < 15 ? "\t" : "\n"));
                }
                fflush(fp);
                fclose(fp);

                /* д .done ����ļ�֪ͨ host �ڵ������Ѿ��� */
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

        /* �ͷŹ�ϣ�����ͱ�ƽ���� */
        for (int i = 0; i < 6; i++) freelist(hashlist_tbl[i]);
        for (int _fi = 0; _fi < 6; _fi++)
            if (face_flat[_fi]) free(face_flat[_fi]);
    }
#endif  



#if !RP_NODE
    {
        /* ������һ�ֵ� .done �ļ� */
        for (int _nid = 0; _nid < _MAX_NODE; _nid++) {
            char _donefname[512];
            sprintf(_donefname, "%s_udf_node_%04d.done", save_root, _nid);
            remove(_donefname);
        }

        /* ��ѯ�ȴ����м���ڵ�� .done �ļ�
         *   - .done �ļ��������� 5 �β�������Ϊȫ������
         *   - ���ٵȴ� 20 �ֺ�ſ�ʼ�ж�(��ֹ Node 1 ��д��ͱ���⵽)
         */
        int _wait_count = 0, _done_found = 0, _stable_count = 0, _last_found = -1;
        int _max_found = 0;
        while (_wait_count < 600) {
            _done_found = 0;
            for (int _nid = 0; _nid < _MAX_NODE; _nid++) {
                char _donefname[512];
                sprintf(_donefname, "%s_udf_node_%04d.done", save_root, _nid);
                FILE *_fp_done = fopen(_donefname, "r");
                if (_fp_done != NULL) { fclose(_fp_done); _done_found++; }
            }
            if (_done_found > _max_found) {
                _max_found = _done_found;
                _stable_count = 0;
            }
            if (_done_found == _last_found) {
                _stable_count++;
            } else {
                _stable_count = 0;
            }
            _last_found = _done_found;
            if (_stable_count >= 30 && _wait_count >= 100) break;
            { volatile int _k = 0; for (int _j = 0; _j < 200000; _j++) _k++; }
            _wait_count++;
        }
        Message("[Host] polled .done files: found=%d/%d (wait=%d, stable=%d)\n",
                _done_found, _max_found, _wait_count, _stable_count);

        /* ============================================================
         *  PASS 1: �������нڵ��ļ��еĻ�������
         *  ��ȡÿ���ڵ��ļ���: �ڵ�ID + 6��face���� + 8������ֵ
         *  �ۼ����нڵ����������/���ͨ��
         *  ��¼ÿ���ڵ�� face ����������(���ں����鲢)
         * ============================================================ */
        int  face_total_count[6] = {0, 0, 0, 0, 0, 0};
        int  face_node_count[6][_MAX_NODE];
        real sum_mass_flow = 0.0;
        real sum_ppm_no_flux  = 0.0, sum_ppm_no2_flux = 0.0, sum_ppm_nh3_flux = 0.0;
        real sum_in_total  = 0.0;
        real sum_in_ppm_no_flux  = 0.0, sum_in_ppm_no2_flux = 0.0, sum_in_ppm_nh3_flux = 0.0;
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
            double lm, lpno, lpno2, lpnh3, lit, lpino, lpino2, lpinh3;
            char  linebuf[2048];

            /* ��ȡ�ڵ�ID(֧��tab/�ո�ָ�) */
            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { Message("[Host] PASS1: node %d (%s): fgets(line1) failed\n", nid, tmpfname); fclose(fp); continue; }
            if (sscanf(linebuf, "%d", &read_node_id) != 1)
            { Message("[Host] PASS1: node %d (%s): sscanf(node_id) failed, linebuf='%s'\n", nid, tmpfname, linebuf); fclose(fp); continue; }

            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { Message("[Host] PASS1: node %d (%s): fgets(line2) failed\n", nid, tmpfname); fclose(fp); continue; }
            if (sscanf(linebuf, "%d%d%d%d%d%d",
                       &lc[0], &lc[1], &lc[2], &lc[3], &lc[4], &lc[5]) != 6)
            { Message("[Host] PASS1: node %d (%s): sscanf(lc) failed, linebuf='%s'\n", nid, tmpfname, linebuf); fclose(fp); continue; }

            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { Message("[Host] PASS1: node %d (%s): fgets(line3) failed\n", nid, tmpfname); fclose(fp); continue; }
            if (sscanf(linebuf, "%lf%lf%lf%lf%lf%lf%lf%lf",
                       &lm, &lpno, &lpno2, &lpnh3, &lit, &lpino, &lpino2, &lpinh3) != 8)
            { Message("[Host] PASS1: node %d (%s): sscanf(summary) failed, linebuf='%s'\n", nid, tmpfname, linebuf); fclose(fp); continue; }
            fclose(fp);

            for (int fi = 0; fi < 6; fi++) {
                face_total_count[fi]  += lc[fi];
                face_node_count[fi][nid] = lc[fi];
            }
            sum_mass_flow       += lm;
            sum_ppm_no_flux     += lpno;
            sum_ppm_no2_flux    += lpno2;
            sum_ppm_nh3_flux    += lpnh3;
            sum_in_total        += lit;
            sum_in_ppm_no_flux  += lpino;
            sum_in_ppm_no2_flux += lpino2;
            sum_in_ppm_nh3_flux += lpinh3;
        }

        real final_in_ppm_no  = 0.0, final_in_ppm_no2 = 0.0, final_in_ppm_nh3 = 0.0;
        if (sum_in_total > 1e-30) {
            final_in_ppm_no  = sum_in_ppm_no_flux  / sum_in_total;
            final_in_ppm_no2 = sum_in_ppm_no2_flux / sum_in_total;
            final_in_ppm_nh3 = sum_in_ppm_nh3_flux / sum_in_total;
        }
        Message("[Host] merged %d node files, "
                "face_total_count=[%d %d %d %d %d %d]\n",
                nodes_found,
                face_total_count[0], face_total_count[1], face_total_count[2],
                face_total_count[3], face_total_count[4], face_total_count[5]);
        Message("[Host] out_mass_flow=%.6e, inlet PPM_NO=%.3f, PPM_NO2=%.3f, PPM_NH3=%.3f\n",
                sum_mass_flow, final_in_ppm_no, final_in_ppm_no2, final_in_ppm_nh3);

        /* ============================================================
         *  д�� output/time_*.xls ��������ļ�
         * ============================================================ */
        real time_step = CURRENT_TIME;
        char filename[512];
        sprintf(filename, "%s%stime_%.1f.xls", save_root, OUTPUT_DIR_NAME, time_step);
        FILE *fout = fopen(filename, "w");
        if (fout == NULL) {
            Message("[Host] FAIL to open %s\n", filename);
        } else {
            fprintf(fout,
                    "time\tmass_flow\tout_ppm_NO\tout_ppm_NO2\tout_ppm_NH3"
                    "\tin_ppm_NO\tin_ppm_NO2\tin_ppm_NH3\n");
            real avg_ppm_no = 0.0, avg_ppm_no2 = 0.0, avg_ppm_nh3 = 0.0;
            if (sum_mass_flow > 1e-30) {
                avg_ppm_no  = sum_ppm_no_flux  / sum_mass_flow;
                avg_ppm_no2 = sum_ppm_no2_flux / sum_mass_flow;
                avg_ppm_nh3 = sum_ppm_nh3_flux / sum_mass_flow;
            }
            fprintf(fout, "%.3f\t%.6e\t%.3f\t%.3f\t%.3f\t%.3f\t%.3f\t%.3f\n",
                    time_step, sum_mass_flow,
                    avg_ppm_no, avg_ppm_no2, avg_ppm_nh3,
                    final_in_ppm_no, final_in_ppm_no2, final_in_ppm_nh3);
            fflush(fout); fclose(fout);
            Message("[Host] wrote %s\n", filename);
        }

        /* ============================================================
         *  PASS 2: ��ÿ�� face �ֱ���� k ·�鲢 + ȥ�� + д��
         *  - ÿ�� face ��� _MAX_NODE(=64) ������Դ
         *  - ÿ��Դά��һ��"��ǰ��"������(16��double)
         *  - ÿ��ȡ������С���������k<=64 ʱ O(k) ����
         *  - д��ʱ�� x/y/z ȥ��(���Ƚ�ǰ3��)
         *  - ���������� face ����������Դ��ر������ļ�
         *  �ڴ�ռ�� = _MAX_NODE * 16 * sizeof(double) �� 10KB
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
                    "x\ty\tz\ttheta\tradius\tT\t"
                    "P\trho\tv_x\tv_y\tv_z\t"
                    "ppm_NO\tppm_NO2\tppm_NH3\tflux\treserved\n");

            /* --- Ϊ��ǰ face �����нڵ������Դ --- */
            MergeSource ms[_MAX_NODE];
            int active_idx[_MAX_NODE];
            int active_n = 0;

            for (int i = 0; i < _MAX_NODE; i++) {
                ms[i].fp = NULL;
                ms[i].has_next = 0;
                ms[i].rows_left = 0;
                for (int d = 0; d < 16; d++) ms[i].cur[d] = 0.0;
            }
            /* ֻ�������ݵĽڵ��ļ�(PASS1���Ѽ�¼���ڵ�����)
             * ���� PASS1 ��δ��ɵĽڵ����鲢 */
            for (int nid = 0; nid < _MAX_NODE; nid++) {
                char nodefname[512];
                sprintf(nodefname, "%s_udf_node_%04d.txt", save_root, nid);
                ms[nid] = ms_open_for_face(nodefname, _fi);
                if (ms[nid].fp != NULL) active_idx[active_n++] = nid;
            }

            /* --- k ·�鲢 + ȥ����� --- */
            long written = 0;
            long dup_dropped = 0;
            long src_read[_MAX_NODE];
            for (int i = 0; i < _MAX_NODE; i++) src_read[i] = 0;
            double prev[16];
            int have_prev = 0;

            Message("[MERGE] face_%d: %d active sources\n", _fi + 1, active_n);
            for (int k = 0; k < active_n; k++) {
                int nid = active_idx[k];
                Message("[MERGE] face_%d: src node=%d rows_left=%d has_next=%d\n",
                        _fi + 1, nid, ms[nid].rows_left, ms[nid].has_next);
            }

            while (1) {
                /* ���ҵ�ǰ��С����: ����ɨ�����л�ԾԴ */
                int min_nid = -1;
                for (int k = 0; k < active_n; k++) {
                    int nid = active_idx[k];
                    if (!ms[nid].has_next) continue;
                    if (min_nid < 0) { min_nid = nid; continue; }
                    if (merge_cmp(ms[nid].cur, ms[min_nid].cur) < 0)
                        min_nid = nid;
                }
                if (min_nid < 0) break;  /* ����Դ���Ѷ��� */

                /* ����һ�бȽ� x/y/z (ǰ3��) */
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
                    for (int d = 0; d < 16; d++) prev[d] = ms[min_nid].cur[d];
                    have_prev = 1;
                    for (int d = 0; d < 16; d++) {
                        fprintf(fface, "%.6e%s",
                                ms[min_nid].cur[d],
                                (d < 15 ? "\t" : "\n"));
                    }
                    written++;
                } else {
                    dup_dropped++;
                }
                src_read[min_nid]++;
                /* �ƽ���Դ����һ�� */
                merge_read_row(&ms[min_nid]);
            }

            Message("[MERGE] face_%d: written=%ld dup_dropped=%ld\n",
                    _fi + 1, written, dup_dropped);
            for (int k = 0; k < active_n; k++) {
                int nid = active_idx[k];
                Message("[MERGE] face_%d: src node=%d -> read=%ld (expected=%d)\n",
                        _fi + 1, nid, src_read[nid], face_node_count[_fi][nid]);
            }

            /* �رյ�ǰ face ����������Դ */
            for (int k = 0; k < active_n; k++)
                ms_close(&ms[active_idx[k]]);

            fflush(fface);
            fclose(fface);
            Message("[Host] wrote %s (written=%ld rows, raw_total=%d)\n",
                    filename, written, face_total_count[_fi]);
        }

        /* �������� face д����ɺ�Ľڵ���ʱ�ļ� */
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

    /* --- ǰ 5 ���ٶ�Ϊ 0���ȴ������ȶ����ٿ�ʼ���� --- */
    if (CURRENT_TIME >= 0.0 && CURRENT_TIME < 5.0)
        v_input = 0.0;

    /* --- t >= 5.0 ʱʹ�� data.csv �ж�ȡ�� input_vel --- */
    if (CURRENT_TIME >= 5.0)
    {
        v_input = input_vel;   /* �� EXECUTE_AT_END ����ÿ��ʱ�䲽���� */
    }

    face_t f;
    real x[ND_ND];            /* �洢���������� */
    begin_f_loop(f, t)        /* �����߽�������� face */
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