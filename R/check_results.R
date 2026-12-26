# Read-only check of project groups, memberships, pairs and prediction errors.
# This script reads exported CSVs without extracting files or loading packages.
if (!l10n_info()[["UTF-8"]]) {
    for (candidate in c(".UTF-8", "C.UTF-8", "en_US.UTF-8")) {
        suppressWarnings(Sys.setlocale("LC_CTYPE", candidate))
        if (l10n_info()[["UTF-8"]]) break
    }
}
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1L) stop("Supply one exported project ZIP.")
path <- normalizePath(args[1], mustWork = TRUE)
read_table <- function(name) {
    con <- unz(path, paste0("tables/", name, ".csv"), open = "rb")
    on.exit(close(con))
    lines <- readLines(con, warn = FALSE, encoding = "UTF-8")
    read.csv(text = lines, colClasses = "character", check.names = FALSE,
             stringsAsFactors = FALSE, na.strings = character(0), comment.char = "",
             encoding = "UTF-8")
}
fail <- function(info) stop(info, call. = FALSE)
assert <- function(test, info) if (!isTRUE(test)) fail(info)
num <- function(text) {
    result <- suppressWarnings(as.numeric(text))
    if (any(!is.finite(result))) fail("A required numeric field is invalid.")
    result
}
check <- function(expected, value, label, scale = 0) {
    if (is.na(expected)) {
        assert(identical(value, ""), paste(label, "should be undefined."))
    } else {
        observed <- num(value)
        tol <- 1e-10 * max(abs(expected), abs(observed)) + 1e-13 * abs(scale)
        assert(length(observed) == 1L && abs(expected - observed) <= tol,
               paste("Numerical mismatch for", label))
    }
}

all_rows <- read_table("all-records")
rows <- read_table("evidence")
groups <- read_table("groups")
members <- read_table("members")
pairs <- read_table("pairs")
points <- read_table("points")
assert(!anyDuplicated(all_rows$id) && all(all_rows$status %in% c("Included", "Excluded", "Pending")),
       "Duplicate identifiers or invalid decision.")
# Independently derive eligibility from the paper table and raw row decisions.
# The archive verifier checks the reasons and the saved signatures against JSON.
active <- all_rows$status
if (any(c("paper_key", "analysis_status") %in% names(all_rows))) {
    assert(all(c("paper_key", "analysis_status") %in% names(all_rows)),
           "The source decision fields are incomplete.")
    papers <- read_table("paper-screening")
    assert(all(c("key", "decision", "reasons", "records", "signature", "changed",
                 "included", "withheld", "excluded", "pending") %in% names(papers)),
           "The paper screening table is incomplete.")
    assert(!anyDuplicated(papers$key) && all(grepl("^[0-9a-f]{64}$", papers$key)) &&
           all(grepl("^[0-9a-f]{64}$", papers$signature)), "Invalid paper identifier or signature.")
    assert(all(papers$decision %in% c("Clear", "Hold", "Include", "Exclude")) &&
           all((papers$decision == "Clear") == !nzchar(papers$reasons)),
           "Invalid paper decision or missing reason.")
    assert(all(papers$changed %in% c("True", "False")) &&
           !any(papers$changed == "True" & papers$decision == "Include"),
           "An outdated paper choice cannot authorize inclusion.")
    idx <- match(all_rows$paper_key, papers$key)
    assert(!anyNA(idx), "A measurement has no matching paper decision.")
    blocked <- papers$decision[idx] %in% c("Hold", "Exclude")
    active[blocked & active == "Included"] <- "Withheld"
    assert(identical(active, all_rows$analysis_status), "Incorrect effective paper selection.")
    assert(all(tabulate(idx, nbins = nrow(papers)) == num(papers$records)),
           "Incorrect number of records for a paper.")
    for (status in c("Included", "Withheld", "Pending", "Excluded")) {
        totals <- tabulate(idx[active == status], nbins = nrow(papers))
        assert(all(totals == num(papers[[tolower(status)]])), "Paper decision totals differ.")
    }
}
selected <- all_rows[active == "Included", , drop = FALSE]
rownames(selected) <- NULL
assert(identical(selected, rows), "Included table disagrees with the review decisions.")
assert(!anyDuplicated(members$id) && setequal(rows$id, members$id), "Group membership is incomplete.")
assert(!anyDuplicated(groups$key) && setequal(groups$key, members$group), "Unknown group identifier.")
assert(!anyDuplicated(pairs$key) && setequal(pairs$key, points$series), "Unknown pair identifier.")
values <- num(rows$normalized)
factors <- c("Pa" = 1e-6, "kPa" = .001, "GPa" = 1000, "mm/s" = .001, "cm/s" = .01,
             "m" = 1000, "cm" = 10, "\u03bcm" = .001, "\u00b5m" = .001, "um" = .001,
             "L" = .001, "fraction" = 100, "J" = 1e-6, "kJ" = .001, "kWh" = 3.6,
             "g" = .001, "mg" = 1e-6)
standards <- c("Pa" = "MPa", "kPa" = "MPa", "GPa" = "MPa", "N/mm2" = "MPa", "N/mm\u00b2" = "MPa",
               "cm/s" = "m/s", "mm/s" = "m/s", "m" = "mm", "cm" = "mm",
               "\u03bcm" = "mm", "\u00b5m" = "mm", "um" = "mm", "L" = "m3", "m\u00b3" = "m3",
               "fraction" = "%", "\uff05" = "%", "percent" = "%", "J" = "MJ", "kJ" = "MJ",
               "kWh" = "MJ", "g" = "kg", "mg" = "kg")
standard <- unname(standards[all_rows$unit])
unknown <- is.na(standard)
standard[unknown] <- all_rows$unit[unknown]
assert(all(nzchar(all_rows$unit)) && all(standard == all_rows$standard), "Incorrect unit label.")
multipliers <- unname(factors[all_rows$unit])
multipliers[is.na(multipliers)] <- 1
converted <- num(all_rows$value) * multipliers
assert(all(abs(num(all_rows$normalized) - converted) <= 1e-12 * abs(converted)),
       "Unit conversion disagrees with the source value.")

# Check the declared study and context against the row identities.
study <- ifelse(nzchar(rows$doi), rows$doi, ifelse(nzchar(rows$source_id), rows$source_id,
         ifelse(nzchar(rows$title),
                ifelse(nzchar(rows$year), paste0(rows$title, " (", rows$year, ")"), rows$title),
                paste0("Unassigned \u00b7 ", ifelse(nzchar(rows$batch_id), rows$batch_id, rows$source)))))
kind <- ifelse(nzchar(rows$doi), "doi", ifelse(nzchar(rows$source_id), "linked",
        ifelse(nzchar(rows$title), "title", "batch")))
study_key <- paste(kind, study, ifelse(kind == "title", rows$title, ""),
                   ifelse(kind == "title", rows$year, ""), sep = "\034")
context <- paste(study_key, rows$product, rows$scale, rows$basis, sep = "\034")
keys <- paste(context, rows$metric, rows$standard, sep = "\034")
if ("tables/sensitivity.csv" %in% unzip(path, list = TRUE)$Name) {
    scenarios <- read_table("sensitivity")
    # Reconstruct cohorts from the original decisions and study identities.
    group_key <- function(d, u) paste(d$metric, u, d$product, d$scale, d$basis, sep = "\034")
    cluster <- group_key(rows, rows$standard)
    signaled <- papers$decision[match(rows$paper_key, papers$key)] != "Clear"
    ready <- function(d) nzchar(d$product) & nzchar(d$basis) & nzchar(d$scale) &
        (nzchar(d$doi) | nzchar(d$source_id) | nzchar(d$title))
    affected <- ready(all_rows) & all_rows$status == "Included" &
        papers$decision[match(all_rows$paper_key, papers$key)] != "Clear"
    expected <- intersect(unique(cluster[ready(rows)]), group_key(all_rows, all_rows$standard)[affected])
    scenario_key <- group_key(scenarios, scenarios$unit)
    assert(setequal(scenario_key, expected) && !anyDuplicated(scenario_key), "Incomplete sensitivity cohorts.")
    subsets <- split(which(ready(rows)), cluster[ready(rows)])
    for (i in seq_len(nrow(scenarios))) {
        s <- scenarios[i, ]
        selected_ids <- subsets[[scenario_key[i]]]
        summary_value <- function(idx, prefix) {
            splits <- split(values[idx], study_key[idx])
            assert(identical(paste(rows$id[idx], collapse = " "), s[[paste0(prefix, "_ids")]]),
                   "Wrong sensitivity records.")
            assert(length(idx) == num(s[[paste0(prefix, "_rows")]]) &&
                       length(splits) == num(s[[paste0(prefix, "_studies")]]), "Wrong sensitivity counts.")
            v <- if (length(splits)) median(vapply(splits, median, numeric(1))) else NA_real_
            check(v, s[[paste0(prefix, "_median")]], "median of study medians")
            v
        }
        a <- summary_value(selected_ids[!signaled[selected_ids]], "clear")
        b <- summary_value(selected_ids, "selected")
        check(b - a, s$difference, "screening difference", max(abs(c(a,b)), na.rm=TRUE))
        check(if (!is.na(a) && a > 0) (b - a) * 100 / a else NA_real_, s$relative_percent, "relative difference", 100)
    }
    cat(sprintf("R verified %d sensitivity cohorts.\n", nrow(scenarios)))
}
assert(length(unique(keys)) == nrow(groups), "Unexpected number of outcome groups.")
by_group <- split(match(members$id, rows$id), members$group)
for (i in seq_len(nrow(groups))) {
    group <- groups[i, ]
    idx <- by_group[[group$key]]
    v <- values[idx]
    assert(length(v) == num(group$n), "Group count differs.")
    assert(length(unique(keys[idx])) == 1L && all(study[idx] == group$study),
           "Inconsistent study identity in group.")
    assert(all(rows$standard[idx] == group$unit), "Standardized unit differs.")
    for (key in c("product", "scale", "basis", "metric")) {
        assert(all(rows[[key]][idx] == group[[key]]), paste("Inconsistent group field", key))
    }
    check(mean(v), group$mean, "mean", max(abs(v)))
    check(median(v), group$median, "median", max(abs(v)))
    check(min(v), group$min, "min")
    check(max(v), group$max, "max")
    check(sd(v), group$sd, "sample SD", max(abs(v)))
}

x_idx <- match(points$x_id, rows$id)
y_idx <- match(points$y_id, rows$id)
assert(!anyNA(x_idx) && !anyNA(y_idx), "Missing paired identifier.")
assert(all(num(points$x) == values[x_idx]) && all(num(points$y) == values[y_idx]), "Paired measurement mismatch.")
assert(all(points$label == rows$label[x_idx]) && all(points$label == rows$label[y_idx]),
       "Paired labels disagree.")
labels <- paste(keys, rows$label, sep = "\034")
ambiguous <- duplicated(labels) | duplicated(labels, fromLast = TRUE)
assert(all(nzchar(points$label)) && !any(ambiguous[c(x_idx, y_idx)]), "Ambiguous sample identifier.")
by_series <- split(seq_len(nrow(points)), points$series)
for (i in seq_len(nrow(pairs))) {
    fit <- pairs[i, ]
    idx <- by_series[[fit$key]]
    x <- values[x_idx[idx]]
    y <- values[y_idx[idx]]
    assert(length(x) == num(fit$n) && length(x) >= 3 && !anyDuplicated(points$label[idx]),
           "Invalid paired series.")
    assert(all(rows$metric[x_idx[idx]] == fit$x_metric) && all(rows$metric[y_idx[idx]] == fit$y_metric),
           "Paired outcome mismatch.")
    source_rows <- c(x_idx[idx], y_idx[idx])
    assert(fit$x_metric != fit$y_metric && all(rows$standard[x_idx[idx]] == fit$x_unit) &&
           all(rows$standard[y_idx[idx]] == fit$y_unit), "Paired units or outcomes differ.")
    assert(length(unique(context[source_rows])) == 1L && all(study[source_rows] == fit$study),
           "Paired study identity differs.")
    for (key in c("product", "scale", "basis")) {
        assert(all(rows[[key]][source_rows] == fit[[key]]), paste("Inconsistent pair field", key))
    }
    sx <- x - x[1]
    sy <- y - y[1]
    mx <- mean(sx)
    my <- mean(sy)
    dx <- sx - mx
    dy <- sy - my
    baseline <- mean(abs(dy)) * length(y) / (length(y) - 1)
    check(baseline, fit$baseline_mae, "mean baseline MAE", max(abs(y)))
    slope <- intercept <- r <- mae <- NA_real_
    if (length(unique(x)) > 1) {
        slope <- sum(dx * dy) / sum(dx^2)
        intercept <- sum(c(y[1], my, -slope * x[1], -slope * mx))
        if (length(unique(y)) > 1) r <- cor(sx, sy)
        leverage <- 1 / length(x) + dx^2 / sum(dx^2)
        # Refit the high-leverage cases directly. Otherwise a nonzero
        # denominator can round to zero when one sample dominates X.
        errors <- numeric(length(x))
        low <- 1 - leverage > 0.001
        errors[low] <- abs((dy[low] - slope * dx[low]) / (1 - leverage[low]))
        for (j in which(!low)) {
            tx <- x[-j]
            ty <- y[-j]
            if (length(unique(tx)) < 2L) {
                errors[j] <- NA_real_
                next
            }
            tx0 <- tx[1]
            ty0 <- ty[1]
            tx <- tx - tx0
            ty <- ty - ty0
            tx_mean <- mean(tx)
            ty_mean <- mean(ty)
            b <- sum((tx - tx_mean) * (ty - ty_mean)) / sum((tx - tx_mean)^2)
            errors[j] <- abs(sum(c(y[j] - ty0, -ty_mean, -b * (x[j] - tx0 - tx_mean))))
        }
        mae <- mean(errors)
    }
    slope_scale <- if (is.na(slope)) 0 else sqrt(sum(dy^2) / sum(dx^2))
    check(slope, fit$slope, "slope", slope_scale)
    intercept_scale <- max(abs(y), abs(x) * slope_scale)
    check(intercept, fit$intercept, "intercept", intercept_scale)
    check(r, fit$r, "correlation", 1)
    check(mae, fit$loo_mae, "linear MAE", max(abs(y)))
}
cat(sprintf("R verified %d included values, %d summary groups and %d paired series.\n",
            nrow(rows), nrow(groups), nrow(pairs)))
