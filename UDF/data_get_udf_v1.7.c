#include "udf.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <float.h>
#include <time.h>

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
#define facetwo    25217
#define facethree  25103
#define facefour   25057
#define facefive   24754
#define facesix    362

#define faceinput       220
#define faceinputnh3    219
#define faceoutput      235

#define MM_NO    30.0
#define MM_NO2   46.0
#define MM_NH3   17.0

#define SPE_NO     2
#define SPE_NO2    3
#define SPE_NH3    5

#define R_UNIV   8314.0      /* universal gas constant J/(kmol*K) */

real input_vel = 0.0;          
real input_nh3_vel = 0.0;      
/* ===== v1.6 ?? data.csv ?? y_no / y_no2 / t_gas ???===== */
real input_y_no  = 5.379e-3;   /* ? NO   (kg/kg)? = ?? BC ? */
real input_y_no2 = 9.56e-4;    /* ? NO2  (kg/kg)? = ?? BC ? */
real input_T_gas = 587.0;      /* ? (K)? = ?? BC ?        */
/* ================= CSV data reading ================= */
static FILE *csv_fp     = NULL;  /* data.csv file pointer */
static int   csv_line   = 0;     /* current line read */
static int   csv_opened = 0;     /* data.csv opened: 0=no 1=yes */
static time_t sim_start  = 0;     /* wall-clock start time */
static char  csv_path[512] = "F:/ERIC/data_get_one/data_get_one_keep/data.csv";
/* ============================================================== */

static char save_root[512] = "F:/ERIC/data_get_one/data_get_one_keep/";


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

    sim_start = time(NULL);
    Message0("UDF: data_get_udf.c loaded. Output dirs prepared. Wall clock started.\n");

    /* ============== read initial velocity from data.csv ============== */
    csv_fp = fopen(csv_path, "r");
    if (csv_fp == NULL)
    {
        csv_opened = 0;
        Message0("*** WARNING ***: Cannot open data.csv at: %s\n", csv_path);
        Message0("                    input_vel will remain at default value.\n");
        input_vel = 0.0;
        input_nh3_vel = 0.0;
    }
    else
    {
        csv_opened = 1;
        char linebuf[512];

        /* --- skip header "time,v_gas,v_nh3,nsr" --- */
        if (fgets(linebuf, sizeof(linebuf), csv_fp) != NULL)
        {
            Message0("UDF: data.csv opened. Header skipped: %s", linebuf);
        }

        /* --- read first data line: t=0.0s velocities + composition (v1.6) --- */
        if (fgets(linebuf, sizeof(linebuf), csv_fp) != NULL)
        {
            double t_read = 0.0, v_read = 0.0, nh3_read = 0.0, nsr_read = 0.0;
            double yno_read = 0.0, yno2_read = 0.0, tgas_read = 0.0;
            int nfield = sscanf(linebuf, "%lf,%lf,%lf,%lf,%lf,%lf,%lf",
                                &t_read, &v_read, &nh3_read, &nsr_read,
                                &yno_read, &yno2_read, &tgas_read);
            if (nfield >= 4)
            {
                input_vel     = (real)v_read;
                input_nh3_vel = (real)nh3_read;
                if (nfield >= 7)   /* ?? y_no / y_no2 / t_gas */
                {
                    input_y_no  = (real)yno_read;
                    input_y_no2 = (real)yno2_read;
                    input_T_gas = (real)tgas_read;
                }
                csv_line  = 1;
                Message0("UDF: Line 1 read: t=%.2f s, v_gas=%.3f, v_nh3=%.3f, "
                         "y_no=%.6e, y_no2=%.6e, T=%.1f K  (nfield=%d)\n",
                         t_read, v_read, nh3_read,
                         input_y_no, input_y_no2, input_T_gas, nfield);
            }
            else
            {
                Message0("UDF: Line 1 parse failed, using input_vel=0.0\n");
                input_vel = 0.0;
                input_nh3_vel = 0.0;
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
 *  MergeSource: k-way merge source
 *  Memory: _MAX_NODE * 16 * sizeof(double) ~ 10KB
 * ============================================================ */
typedef struct {
    FILE  *fp;
    double cur[16];   /* current row */
    int    has_next;  /* has next row */
    int    rows_left; /* remaining rows for this face */
} MergeSource;

/* read one row (16 doubles) from file, return 0 if EOF */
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

/* sort key: radius(c4) -> theta(c3) -> x/y/z(c0..c2)
 * same as compare_mynode / original qsort order */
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

/* open node file, skip to face_idx data section
 * file format: (1 int node_id) + 6 face counts + 14 summary values
 *   then face data (16 doubles per row)
 * skip face_0 .. face_{face_idx-1} data
 * return MergeSource positioned at face_idx data */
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
    /* 14 summary values (was 8 in v1.3) */
    double dum[14];
    if (fscanf(fp, "%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf",
               &dum[0], &dum[1], &dum[2], &dum[3],
               &dum[4], &dum[5], &dum[6], &dum[7],
               &dum[8], &dum[9], &dum[10], &dum[11],
               &dum[12], &dum[13]) != 14)
    { Message("[Host] PASS2: %s: fscanf(summary) failed\n", nodefname); fclose(fp); return ms; }

    /* skip face_0 .. face_{face_idx-1} data (16 doubles per row) */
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


    /* ============ read next line from data.csv to update inlet velocities ============ */
#if !RP_NODE  /* --- HOST: read CSV, then send input_vel & input_nh3_vel to compute nodes --- */
    /* --- lazy init: DEFINE_INIT is skipped when a .dat is read in --- */
    if (!csv_opened)
    {
        csv_fp = fopen(csv_path, "r");
        if (csv_fp != NULL)
        {
            char hdr[512];
            csv_opened = 1;
            if (fgets(hdr, sizeof(hdr), csv_fp) != NULL)
                Message0("UDF: [lazy] data.csv opened, header skipped.\n");
            {
                int nskip = (int)(CURRENT_TIME / 0.1 + 0.5);
                int k;
                for (k = 0; k < nskip; k++)
                    if (fgets(hdr, sizeof(hdr), csv_fp) == NULL) break;
                if (nskip > 0)
                    Message0("UDF: [lazy] flow-time=%.2f s, skipped %d rows\n",
                             CURRENT_TIME, k);
            }
            if (fgets(hdr, sizeof(hdr), csv_fp) != NULL)
            {
                double t0 = 0.0, v0 = 0.0, n0 = 0.0, s0 = 0.0;
                double y0 = 0.0, y20 = 0.0, T0 = 0.0;
                int nf = sscanf(hdr, "%lf,%lf,%lf,%lf,%lf,%lf,%lf",
                                &t0, &v0, &n0, &s0, &y0, &y20, &T0);
                if (nf >= 4)
                {
                    input_vel     = (real)v0;
                    input_nh3_vel = (real)n0;
                }
                if (nf >= 7)
                {
                    input_y_no  = (real)y0;
                    input_y_no2 = (real)y20;
                    input_T_gas = (real)T0;
                }
                csv_line = 1;
                Message0("UDF: [lazy] line 1 -> t=%.2f v_gas=%.3f v_nh3=%.3f "
                         "y_no=%.6e y_no2=%.6e T=%.1f (nf=%d)\n",
                         t0, v0, n0, input_y_no, input_y_no2, input_T_gas, nf);
            }
        }
        else
        {
            Message0("*** WARNING ***: [lazy] cannot open data.csv at: %s\n", csv_path);
        }
    }
    if (csv_opened && csv_fp != NULL)
    {
        char linebuf[512];
        if (fgets(linebuf, sizeof(linebuf), csv_fp) != NULL)
        {
            double t_read = 0.0, v_read = 0.0, nh3_read = 0.0, nsr_read = 0.0;
            double yno_read = 0.0, yno2_read = 0.0, tgas_read = 0.0;
            int nfield = sscanf(linebuf, "%lf,%lf,%lf,%lf,%lf,%lf,%lf",
                                &t_read, &v_read, &nh3_read, &nsr_read,
                                &yno_read, &yno2_read, &tgas_read);
            if (nfield >= 4)
            {
                input_vel     = (real)v_read;
                input_nh3_vel = (real)nh3_read;
                if (nfield >= 7)
                {
                    input_y_no  = (real)yno_read;
                    input_y_no2 = (real)yno2_read;
                    input_T_gas = (real)tgas_read;
                }
                csv_line++;
                Message0("UDF: line %d -> t=%.2f s, v_gas=%.3f, v_nh3=%.3f, "
                         "y_no=%.6e, y_no2=%.6e, T=%.1f K\n",
                         csv_line, t_read, v_read, nh3_read,
                         input_y_no, input_y_no2, input_T_gas);
            }
            else
            {
                Message0("UDF: data.csv line parse skipped (non-numeric)\n");
            }
        }
        else
        {
            fclose(csv_fp);
            csv_fp     = NULL;
            csv_opened = 0;
            Message0("UDF: data.csv EOF reached. velocities kept at last values "
                     "(v_gas=%.3f, v_nh3=%.3f)\n",
                     input_vel, input_nh3_vel);
        }
    }
#if RP_HOST
    host_to_node_real_1(input_vel);        /* host sends flue-gas velocity */
    host_to_node_real_1(input_nh3_vel);    /* host sends NH3 velocity */
    host_to_node_real_1(input_y_no);       /* v1.6: host sends NO mass fraction  */
    host_to_node_real_1(input_y_no2);      /* v1.6: host sends NO2 mass fraction */
    host_to_node_real_1(input_T_gas);      /* v1.6: host sends gas temperature   */
#endif
#endif



#if !RP_HOST  /* --- COMPUTE NODES: receive velocities, then collect face data --- */
#if RP_NODE
    host_to_node_real_1(input_vel);        /* node receives flue-gas velocity */
    host_to_node_real_1(input_nh3_vel);    /* node receives NH3 velocity */
    host_to_node_real_1(input_y_no);       /* v1.6: node receives NO mass fraction  */
    host_to_node_real_1(input_y_no2);      /* v1.6: node receives NO2 mass fraction */
    host_to_node_real_1(input_T_gas);      /* v1.6: node receives gas temperature   */
#endif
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

        /* --- inlet accumulators (filled by faceinput / faceinputnh3 below) --- */
        real f1_in_total_flux = 0.0;
        real f1_in_mmol_no  = 0.0;
        real f1_in_mmol_no2 = 0.0;
        real f1_in_mmol_nh3 = 0.0;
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

                /*
                 * mmol/s through this face:
                 *   mmol_i/s = flux * Y_i / MM_i * 1e6
                 *   (flux * Y_i / MM_i gives kmol/s, * 1e6 converts to mmol/s)
                 *   flux  = mass flow rate (kg/s) from F_FLUX
                 *   Y_i   = mass fraction of species i
                 *   MM_i  = molecular weight (kg/kmol)
                 */
                real mmol_NO_s  = flux * Y_NO  / MM_NO  * 1.0e6;
                real mmol_NO2_s = flux * Y_NO2 / MM_NO2 * 1.0e6;
                real mmol_NH3_s = flux * Y_NH3 / MM_NH3 * 1.0e6;

                /*
                 * PPM concentration (for ppm_data.xls weighted average only)
                 *   c_i      = rho * Y_i / MM_i               (kmol/m3)
                 *   c_total  = P_abs / (R_univ * T)            (kmol/m3)
                 *   X_i      = c_i / c_total
                 *   ppm_i    = X_i * 1e6
                 *            = rho * Y_i * R_univ * T / (MM_i * P_abs) * 1e6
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
                data.datakeep[11] = mmol_NO_s;    /* was ppm_NO in v1.3 */
                data.datakeep[12] = mmol_NO2_s;   /* was ppm_NO2 in v1.3 */
                data.datakeep[13] = mmol_NH3_s;   /* was ppm_NH3 in v1.3 */
                data.datakeep[14] = flux;
                data.datakeep[15] = 0.0;

                hashfaction(hashlist_tbl[facenum], &data);
            }
            end_f_loop(f, t)
        }

        /* --- inlet faces: NO/NO2 from faceinput (220), NH3 from faceinputnh3 (219)
         *     f1_in_total_flux = total mass flow of both inlet faces
         *     (used as the denominator of the flux-weighted PPM average) --- */
        {
            Thread *t_in = Lookup_Thread(domain, faceinput);
            if (t_in == NULL)
                Message("WARNING: faceinput ID=%d: Lookup_Thread returned NULL!\n", faceinput);
            else
            {
                int f_in_count = 0;
                face_t f_in;
                begin_f_loop(f_in, t_in)
                {
                    f_in_count++;
                    cell_t  c0  = F_C0(f_in, t_in);
                    Thread *tc0 = THREAD_T0(t_in);
                    real rho   = C_R(c0, tc0);
                    real P_abs = C_P(c0, tc0) + RP_Get_Real("operating-pressure");
                    real T     = C_T(c0, tc0);
                    real Y_NO  = F_YI(f_in,  t_in,  SPE_NO);
                    real Y_NO2 = F_YI(f_in,  t_in,  SPE_NO2);
                    real flux  = fabs(F_FLUX(f_in, t_in));

                    real mmol_NO_s  = flux * Y_NO  / MM_NO  * 1.0e6;
                    real mmol_NO2_s = flux * Y_NO2 / MM_NO2 * 1.0e6;

                    real Pt = (P_abs > 1.0) ? P_abs : 1.0;
                    real factor = R_UNIV * T / Pt * 1.0e6;
                    real ppm_NO  = rho * Y_NO  / MM_NO  * factor;
                    real ppm_NO2 = rho * Y_NO2 / MM_NO2 * factor;

                    f1_in_total_flux   += flux;
                    f1_in_mmol_no      += mmol_NO_s;
                    f1_in_mmol_no2     += mmol_NO2_s;
                    f1_in_ppm_no_flux  += flux * ppm_NO;
                    f1_in_ppm_no2_flux += flux * ppm_NO2;
                }
                end_f_loop(f_in, t_in)
                Message("  faceinput ID=%d: faces=%d\n", faceinput, f_in_count);
            }
        }

        {
            Thread *t_nh3 = Lookup_Thread(domain, faceinputnh3);
            if (t_nh3 == NULL)
                Message("WARNING: faceinputnh3 ID=%d: Lookup_Thread returned NULL!\n", faceinputnh3);
            else
            {
                int f_nh3_count = 0;
                face_t f_nh3;
                begin_f_loop(f_nh3, t_nh3)
                {
                    f_nh3_count++;
                    cell_t  c0  = F_C0(f_nh3, t_nh3);
                    Thread *tc0 = THREAD_T0(t_nh3);
                    real rho   = C_R(c0, tc0);
                    real P_abs = C_P(c0, tc0) + RP_Get_Real("operating-pressure");
                    real T     = C_T(c0, tc0);
                    real Y_NH3 = F_YI(f_nh3, t_nh3, SPE_NH3);
                    real flux  = fabs(F_FLUX(f_nh3, t_nh3));

                    real mmol_NH3_s = flux * Y_NH3 / MM_NH3 * 1.0e6;

                    real Pt = (P_abs > 1.0) ? P_abs : 1.0;
                    real factor = R_UNIV * T / Pt * 1.0e6;
                    real ppm_NH3 = rho * Y_NH3 / MM_NH3 * factor;

                    f1_in_total_flux   += flux;
                    f1_in_mmol_nh3     += mmol_NH3_s;
                    f1_in_ppm_nh3_flux += flux * ppm_NH3;
                }
                end_f_loop(f_nh3, t_nh3)
                Message("  faceinputnh3 ID=%d: faces=%d\n", faceinputnh3, f_nh3_count);
            }
        }

        /* --- outlet face accumulation: mmol/s totals + PPM flux-weighted sums --- */
        real out_mass_flow = 0.0;
        real out_mmol_no  = 0.0;
        real out_mmol_no2 = 0.0;
        real out_mmol_nh3 = 0.0;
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

                    real mmol_NO_s  = flux * Y_NO  / MM_NO  * 1.0e6;
                    real mmol_NO2_s = flux * Y_NO2 / MM_NO2 * 1.0e6;
                    real mmol_NH3_s = flux * Y_NH3 / MM_NH3 * 1.0e6;

                    real Pt = (P_abs > 1.0) ? P_abs : 1.0;
                    real factor = R_UNIV * T / Pt * 1.0e6;
                    real ppm_NO  = rho * Y_NO  / MM_NO  * factor;
                    real ppm_NO2 = rho * Y_NO2 / MM_NO2 * factor;
                    real ppm_NH3 = rho * Y_NH3 / MM_NH3 * factor;

                    out_mass_flow    += flux;
                    out_mmol_no  += mmol_NO_s;
                    out_mmol_no2 += mmol_NO2_s;
                    out_mmol_nh3 += mmol_NH3_s;
                    out_ppm_no_flux  += flux * ppm_NO;
                    out_ppm_no2_flux += flux * ppm_NO2;
                    out_ppm_nh3_flux += flux * ppm_NH3;
                }
                end_f_loop(f_out, t_out)
                Message("  faceoutput ID=%d: faces=%d, out_mass_flow=%.6e, "
                        "out_mmol_NO=%.6e, out_mmol_NO2=%.6e, out_mmol_NH3=%.6e\n",
                        faceoutput, f_out_count, out_mass_flow,
                        out_mmol_no, out_mmol_no2, out_mmol_nh3);
            }
        }

        /* --- log inlet (faceinput + faceinputnh3) mmol/s and PPM concentrations --- */
        Message("  Node %d: inlet: total_flux=%.6e, "
                "in_mmol_NO=%.6e, in_mmol_NO2=%.6e, in_mmol_NH3=%.6e, "
                "in_ppm_NO=%.3f, in_ppm_NO2=%.3f, in_ppm_NH3=%.3f\n",
                myid, f1_in_total_flux,
                f1_in_mmol_no, f1_in_mmol_no2, f1_in_mmol_nh3,
                (f1_in_total_flux > 1e-30) ? f1_in_ppm_no_flux  / f1_in_total_flux : 0.0,
                (f1_in_total_flux > 1e-30) ? f1_in_ppm_no2_flux / f1_in_total_flux : 0.0,
                (f1_in_total_flux > 1e-30) ? f1_in_ppm_nh3_flux / f1_in_total_flux : 0.0);

        /* --- flatten hash tables to sorted arrays --- */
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

        /* --- write node temp file --- */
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
                /* write node ID */
                fprintf(fp, "%d\n", my_id);
                /* write 6 face counts */
                for (int _fi = 0; _fi < 6; _fi++)
                    fprintf(fp, "%d%s",
                            face_local_count[_fi],
                            (_fi < 5 ? "\t" : "\n"));
                /* write 14 summary values:
                 *   [0-7]  mmol/s data: out_mass_flow, out_mmol_NO, out_mmol_NO2, out_mmol_NH3,
                 *                      f1_in_total_flux, f1_in_mmol_NO, f1_in_mmol_NO2, f1_in_mmol_NH3
                 *   [8-13] PPM flux data: out_ppm_NO_flux, out_ppm_NO2_flux, out_ppm_NH3_flux,
                 *                      f1_in_ppm_NO_flux, f1_in_ppm_NO2_flux, f1_in_ppm_NH3_flux
                 */
                fprintf(fp,
                        "%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e"
                        "\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\t%.15e\n",
                        out_mass_flow, out_mmol_no, out_mmol_no2, out_mmol_nh3,
                        f1_in_total_flux, f1_in_mmol_no, f1_in_mmol_no2, f1_in_mmol_nh3,
                        out_ppm_no_flux, out_ppm_no2_flux, out_ppm_nh3_flux,
                        f1_in_ppm_no_flux, f1_in_ppm_no2_flux, f1_in_ppm_nh3_flux);

                Message("  Node %d: wrote _udf_node_%04d.txt, "
                        "face_local_count=[%d %d %d %d %d %d], "
                        "out_mass_flow=%.6e, f1_in_total_flux=%.6e\n",
                        my_id, my_id,
                        face_local_count[0], face_local_count[1],
                        face_local_count[2], face_local_count[3],
                        face_local_count[4], face_local_count[5],
                        out_mass_flow, f1_in_total_flux);

                /* write face data rows */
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

                /* write .done marker file to signal host that node is done */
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

        /* free hash tables and flat arrays */
        for (int i = 0; i < 6; i++) freelist(hashlist_tbl[i]);
        for (int _fi = 0; _fi < 6; _fi++)
            if (face_flat[_fi]) free(face_flat[_fi]);
    }
#endif  



#if !RP_NODE
    {
        /* clean up .done files from previous iteration */
        for (int _nid = 0; _nid < _MAX_NODE; _nid++) {
            char _donefname[512];
            sprintf(_donefname, "%s_udf_node_%04d.done", save_root, _nid);
            remove(_donefname);
        }

        /* poll for .done files from all compute nodes */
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
         *  PASS 1: read all node files, accumulate summary values
         *  Reads node ID + 6 face counts + 14 summary values per node
         *  Accumulates mmol/s totals and PPM flux-weighted sums
         * ============================================================ */
        int  face_total_count[6] = {0, 0, 0, 0, 0, 0};
        int  face_node_count[6][_MAX_NODE];
        /* mmol/s accumulators */
        real sum_mass_flow = 0.0;
        real sum_mmol_no  = 0.0, sum_mmol_no2 = 0.0, sum_mmol_nh3 = 0.0;
        real sum_in_total  = 0.0;
        real sum_in_mmol_no  = 0.0, sum_in_mmol_no2 = 0.0, sum_in_mmol_nh3 = 0.0;
        /* PPM flux-weighted accumulators (for ppm_data.xls) */
        real sum_ppm_no_flux  = 0.0, sum_ppm_no2_flux = 0.0, sum_ppm_nh3_flux = 0.0;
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
            /* mmol/s values */
            double lm, lmno, lmno2, lmnh3, lit, lmino, lmino2, lminh3;
            /* PPM flux-weighted values */
            double lpno, lpno2, lpnh3, lpino, lpino2, lpinh3;
            char  linebuf[2048];

            /* read node ID */
            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { Message("[Host] PASS1: node %d (%s): fgets(line1) failed\n", nid, tmpfname); fclose(fp); continue; }
            if (sscanf(linebuf, "%d", &read_node_id) != 1)
            { Message("[Host] PASS1: node %d (%s): sscanf(node_id) failed, linebuf='%s'\n", nid, tmpfname, linebuf); fclose(fp); continue; }

            /* read 6 face counts */
            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { Message("[Host] PASS1: node %d (%s): fgets(line2) failed\n", nid, tmpfname); fclose(fp); continue; }
            if (sscanf(linebuf, "%d%d%d%d%d%d",
                       &lc[0], &lc[1], &lc[2], &lc[3], &lc[4], &lc[5]) != 6)
            { Message("[Host] PASS1: node %d (%s): sscanf(lc) failed, linebuf='%s'\n", nid, tmpfname, linebuf); fclose(fp); continue; }

            /* read 14 summary values */
            if (fgets(linebuf, sizeof(linebuf), fp) == NULL)
            { Message("[Host] PASS1: node %d (%s): fgets(line3) failed\n", nid, tmpfname); fclose(fp); continue; }
            if (sscanf(linebuf, "%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf",
                       &lm, &lmno, &lmno2, &lmnh3, &lit, &lmino, &lmino2, &lminh3,
                       &lpno, &lpno2, &lpnh3, &lpino, &lpino2, &lpinh3) != 14)
            { Message("[Host] PASS1: node %d (%s): sscanf(summary) failed, linebuf='%s'\n", nid, tmpfname, linebuf); fclose(fp); continue; }
            fclose(fp);

            for (int fi = 0; fi < 6; fi++) {
                face_total_count[fi]  += lc[fi];
                face_node_count[fi][nid] = lc[fi];
            }
            /* accumulate mmol/s values */
            sum_mass_flow       += lm;
            sum_mmol_no         += lmno;
            sum_mmol_no2        += lmno2;
            sum_mmol_nh3        += lmnh3;
            sum_in_total        += lit;
            sum_in_mmol_no      += lmino;
            sum_in_mmol_no2     += lmino2;
            sum_in_mmol_nh3     += lminh3;
            /* accumulate PPM flux-weighted values */
            sum_ppm_no_flux     += lpno;
            sum_ppm_no2_flux    += lpno2;
            sum_ppm_nh3_flux    += lpnh3;
            sum_in_ppm_no_flux  += lpino;
            sum_in_ppm_no2_flux += lpino2;
            sum_in_ppm_nh3_flux += lpinh3;
        }

        Message("[Host] merged %d node files, "
                "face_total_count=[%d %d %d %d %d %d]\n",
                nodes_found,
                face_total_count[0], face_total_count[1], face_total_count[2],
                face_total_count[3], face_total_count[4], face_total_count[5]);
        Message("[Host] out_mass_flow=%.6e, "
                "out_mmol_NO=%.6e, out_mmol_NO2=%.6e, out_mmol_NH3=%.6e, "
                "in_mmol_NO=%.6e, in_mmol_NO2=%.6e, in_mmol_NH3=%.6e\n",
                sum_mass_flow,
                sum_mmol_no, sum_mmol_no2, sum_mmol_nh3,
                sum_in_mmol_no, sum_in_mmol_no2, sum_in_mmol_nh3);

        real time_step = CURRENT_TIME;

        /* ============================================================
         *  Write output/time_*.xls (mmol/s units)
         * ============================================================ */
        {
            char filename[512];
            sprintf(filename, "%s%stime_%.1f.xls", save_root, OUTPUT_DIR_NAME, time_step);
            FILE *fout = fopen(filename, "w");
            if (fout == NULL) {
                Message("[Host] FAIL to open %s\n", filename);
            } else {
                fprintf(fout,
                        "time\tmass_flow\tout_mmol_NO\tout_mmol_NO2\tout_mmol_NH3"
                        "\tin_mmol_NO\tin_mmol_NO2\tin_mmol_NH3\n");
                fprintf(fout, "%.3f\t%.6e\t%.6e\t%.6e\t%.6e\t%.6e\t%.6e\t%.6e\n",
                        time_step, sum_mass_flow,
                        sum_mmol_no, sum_mmol_no2, sum_mmol_nh3,
                        sum_in_mmol_no, sum_in_mmol_no2, sum_in_mmol_nh3);
                fflush(fout); fclose(fout);
                Message("[Host] wrote %s\n", filename);
            }
        }

        /* ============================================================
         *  Write ppm_data.xls: PPM weighted average time series
         *  Appended each timestep, located at save_root
         *  Header: time, inlet(faceinput+faceinputnh3) PPM, outlet PPM
         * ============================================================ */
        {
            char ppm_fname[512];
            sprintf(ppm_fname, "%sppm_data.xls", save_root);

            FILE *ppm_test = fopen(ppm_fname, "r");
            int need_header = (ppm_test == NULL);
            if (ppm_test != NULL) fclose(ppm_test);

            FILE *fppm = fopen(ppm_fname, "a");
            if (fppm != NULL) {
                if (need_header) {
                    fprintf(fppm,
                            "time\t"
                            "inlet_NO_ppm\tinlet_NO2_ppm\tinlet_NH3_ppm\t"
                            "outlet_NO_ppm\toutlet_NO2_ppm\toutlet_NH3_ppm\n");
                }

                /* outlet PPM weighted average: sum(flux*ppm) / sum(flux) */
                real out_ppm_no_avg = 0.0, out_ppm_no2_avg = 0.0, out_ppm_nh3_avg = 0.0;
                if (sum_mass_flow > 1e-30) {
                    out_ppm_no_avg  = sum_ppm_no_flux  / sum_mass_flow;
                    out_ppm_no2_avg = sum_ppm_no2_flux / sum_mass_flow;
                    out_ppm_nh3_avg = sum_ppm_nh3_flux / sum_mass_flow;
                }

                /* inlet PPM weighted average (faceinput: NO/NO2, faceinputnh3: NH3):
                 * sum(flux*ppm) / sum(flux over both inlet faces) */
                real in_ppm_no_avg = 0.0, in_ppm_no2_avg = 0.0, in_ppm_nh3_avg = 0.0;
                if (sum_in_total > 1e-30) {
                    in_ppm_no_avg  = sum_in_ppm_no_flux  / sum_in_total;
                    in_ppm_no2_avg = sum_in_ppm_no2_flux / sum_in_total;
                    in_ppm_nh3_avg = sum_in_ppm_nh3_flux / sum_in_total;
                }

                fprintf(fppm, "%.3f\t%.3f\t%.3f\t%.3f\t%.3f\t%.3f\t%.3f\n",
                        time_step,
                        in_ppm_no_avg, in_ppm_no2_avg, in_ppm_nh3_avg,
                        out_ppm_no_avg, out_ppm_no2_avg, out_ppm_nh3_avg);
                fflush(fppm);
                fclose(fppm);
                Message("[Host] appended to %s (inlet: NO=%.3f NO2=%.3f NH3=%.3f, "
                        "outlet: NO=%.3f NO2=%.3f NH3=%.3f)\n",
                        ppm_fname,
                        in_ppm_no_avg, in_ppm_no2_avg, in_ppm_nh3_avg,
                        out_ppm_no_avg, out_ppm_no2_avg, out_ppm_nh3_avg);
            } else {
                Message("[Host] FAIL to open %s\n", ppm_fname);
            }
        }

        /* ============================================================
         *  PASS 2: k-way merge + dedup per face, write face_x/time_*.xls
         *  - _MAX_NODE(=64) sources per face
         *  - O(k) min-selection per row (k <= 64)
         *  - x/y/z dedup
         *  Memory: _MAX_NODE * 16 * sizeof(double) ~ 10KB
         * ============================================================ */
        const char *subfilename[] = {"face_1/", "face_2/", "face_3/",
                                      "face_4/", "face_5/", "face_6/"};

        for (int _fi = 0; _fi < 6; _fi++) {
            char filename[512];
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
                    "mmol_NO_s\tmmol_NO2_s\tmmol_NH3_s\tflux\treserved\n");

            /* --- open sources for this face --- */
            MergeSource ms[_MAX_NODE];
            int active_idx[_MAX_NODE];
            int active_n = 0;

            for (int i = 0; i < _MAX_NODE; i++) {
                ms[i].fp = NULL;
                ms[i].has_next = 0;
                ms[i].rows_left = 0;
                for (int d = 0; d < 16; d++) ms[i].cur[d] = 0.0;
            }
            for (int nid = 0; nid < _MAX_NODE; nid++) {
                char nodefname[512];
                sprintf(nodefname, "%s_udf_node_%04d.txt", save_root, nid);
                ms[nid] = ms_open_for_face(nodefname, _fi);
                if (ms[nid].fp != NULL) active_idx[active_n++] = nid;
            }

            /* --- k-way merge + dedup --- */
            long written = 0;
            long dup_dropped = 0;
            long src_read[_MAX_NODE];
            for (int i = 0; i < _MAX_NODE; i++) src_read[i] = 0;
            double prev[16];
            int have_prev = 0;

            while (1) {
                /* find minimum among active sources */
                int min_nid = -1;
                for (int k = 0; k < active_n; k++) {
                    int nid = active_idx[k];
                    if (!ms[nid].has_next) continue;
                    if (min_nid < 0) { min_nid = nid; continue; }
                    if (merge_cmp(ms[nid].cur, ms[min_nid].cur) < 0)
                        min_nid = nid;
                }
                if (min_nid < 0) break;

                /* dedup by x/y/z (first 3 columns) */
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
                merge_read_row(&ms[min_nid]);
            }

            Message("[MERGE] face_%d: written=%ld dup_dropped=%ld\n",
                    _fi + 1, written, dup_dropped);

            /* close all sources */
            for (int k = 0; k < active_n; k++)
                ms_close(&ms[active_idx[k]]);

            fflush(fface);
            fclose(fface);
            Message("[Host] wrote %s (written=%ld rows, raw_total=%d)\n",
                    filename, written, face_total_count[_fi]);
        }

        /* clean up node temp files after all faces done */
        for (int nid = 0; nid < _MAX_NODE; nid++) {
            char tmpfname[512];
            sprintf(tmpfname, "%s_udf_node_%04d.txt", save_root, nid);
            remove(tmpfname);
        }

        {
            time_t now = time(NULL);
            time_t elapsed = (sim_start > 0) ? (now - sim_start) : 0;
            long d = (long)(elapsed / 86400); elapsed %= 86400;
            long h = (long)(elapsed / 3600);  elapsed %= 3600;
            long m = (long)(elapsed / 60);
            long s = (long)(elapsed % 60);
            Message("[Host] done. flow_t=%.1fs | wall: %ldd %02ldh %02ldm %02lds | output: %s\n",
                    CURRENT_TIME, d, h, m, s, save_root);
        }
    }
#endif
}

DEFINE_PROFILE(dynamic_input_vel, t, i)
{
    if (t == NULL) return;

    real v_input = input_vel;

    /* ?? Fluent ? i??
     *   原代码用 if (i == 0) 判断，一旦这�?编号不是 0
     *    no=0o2=1?=3? 2?
     *   ? else ? 0.0 -> ? */
    static int _once_vel = 0;
    if (!_once_vel)
    {
        Message0(">>> [UDF] dynamic_input_vel called: i=%d (v=%.4f)\n",
                 i, (double)v_input);
        _once_vel = 1;
    }

    face_t f;
    begin_f_loop(f, t)
    {
        /* ?? Ansys Fluent UDF Manual p.154 Example 2?
         *   ? p.358 ? i ?????
         *   不需要也不能�? i 去猜类型�? */
        F_PROFILE(f, t, i) = (real)v_input;
    }
    end_f_loop(f, t)
}

DEFINE_PROFILE(dynamic_input_nh3, t, i)
{
    if (t == NULL) return;

    real nh3_input = input_nh3_vel;

    /* 诊断：同 dynamic_input_vel */
    static int _once_nh3v = 0;
    if (!_once_nh3v)
    {
        Message0(">>> [UDF] dynamic_input_nh3 called: i=%d (v=%.4f)\n",
                 i, (double)nh3_input);
        _once_nh3v = 1;
    }

    face_t f;
    begin_f_loop(f, t)
    {
        /* ?? dynamic_input_vel? if (i == 0) ? */
        F_PROFILE(f, t, i) = (real)nh3_input;
    }
    end_f_loop(f, t)
}


/* ==========================================================================
 *  v1.6 ??? profile
 * --------------------------------------------------------------------------
 *  ?? Fluent 2025R1 ?? Boundary Conditions zone = noxinputface?
 *
 *      缁勫�? (Species) -> no   鐨勮川閲忓垎�?? -> udf no_mass_fraction::libudf
 *      缁勫�? (Species) -> no2  鐨勮川閲忓垎�?? -> udf no2_mass_fraction::libudf
 *      ??   (Thermal) -> ?            -> udf gas_temperature::libudf  [??
 *
 *  原理：Fluent 调用组分质量分数 profile 时，参数 i 就是该组分在混合物里�?
 *        ?? F_PROFILE(f, t, i) ?2 ?????
 *        ?? 1??????
 * ========================================================================== */

DEFINE_PROFILE(no_mass_fraction, t, i)
{
    face_t f;
    if (t == NULL) return;

    /* ?? Fluent ?? */
    static int _once_no = 0;
    if (!_once_no)
    {
        Message0(">>> [UDF] no_mass_fraction called: i=%d\n", i);
        _once_no = 1;
    }

    begin_f_loop(f, t)
    {
        /*  Fluent ? i??
         *   ? p.358he index i that is an argument to F_PROFILE is also
         *   an argument to DEFINE_PROFILE and identifies the particular boundary
         *   variable that is to be set鈥濄�??
         *   ??? if ? */
        F_PROFILE(f, t, i) = (real)input_y_no;
    }
    end_f_loop(f, t)
}

DEFINE_PROFILE(no2_mass_fraction, t, i)
{
    face_t f;
    if (t == NULL) return;

    static int _once_no2 = 0;
    if (!_once_no2)
    {
        Message0(">>> [UDF] no2_mass_fraction called: i=%d\n", i);
        _once_no2 = 1;
    }

    begin_f_loop(f, t)
    {
        /* �?? no_mass_fraction锛氱洿鎺ョ敤 Fluent 浼犲叆鐨? i */
        F_PROFILE(f, t, i) = (real)input_y_no2;
    }
    end_f_loop(f, t)
}

DEFINE_PROFILE(gas_temperature, t, i)
{
    face_t f;
    if (t == NULL) return;

    /* ?? Fluent ?? */
    static int _once_T = 0;
    if (!_once_T)
    {
        Message0(">>> [UDF] gas_temperature called: i=%d\n", i);
        _once_T = 1;
    }

    begin_f_loop(f, t)
    {
        F_PROFILE(f, t, i) = (real)input_T_gas;
    }
    end_f_loop(f, t)
}
