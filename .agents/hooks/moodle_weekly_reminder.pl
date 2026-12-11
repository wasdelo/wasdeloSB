#!/usr/bin/env perl
use strict;
use warnings;
use utf8;
use Cwd qw(abs_path);
use File::Basename qw(dirname);
use Time::Local qw(timegm);
use JSON::PP qw();
use Encode qw(decode encode);

binmode STDOUT, ':raw';

my $json = JSON::PP->new->utf8(1);

sub fail_open {
    print "{}\n";
    exit 0;
}

sub parse_ymd_epoch {
    my ($ymd) = @_;
    return undef unless defined $ymd && $ymd =~ /^(\d{4})-(\d{2})-(\d{2})$/;
    my ($y, $m, $d) = (int($1), int($2), int($3));
    return undef if $m < 1 || $m > 12 || $d < 1 || $d > 31;
    my $epoch = eval { timegm(0, 0, 12, $d, $m - 1, $y) };
    return $@ ? undef : $epoch;
}

my $today_override;
my $dry_run = 0;

while (@ARGV) {
    my $arg = shift @ARGV;
    if ($arg eq '--today') {
        $today_override = shift @ARGV;
    } elsif ($arg eq '--dry-run') {
        $dry_run = 1;
    }
}

my $stdin_raw = '';
if (!-t STDIN) {
    local $/;
    my $in = <STDIN>;
    $stdin_raw = $in if defined $in;
}

if ($stdin_raw =~ /\S/) {
    my $payload = eval { $json->decode($stdin_raw) };
    if (ref($payload) eq 'HASH' && defined $payload->{lastUserInput}) {
        my $user_input = $payload->{lastUserInput};
        if ($user_input =~ m{/sync-moodle\b}i) {
            fail_open();
        }
    }
}

my $today_str;
if (defined $today_override) {
    $today_str = $today_override;
} else {
    my (undef, undef, undef, $mday, $mon, $year) = localtime();
    $today_str = sprintf('%04d-%02d-%02d', $year + 1900, $mon + 1, $mday);
}

my $today_epoch = parse_ymd_epoch($today_str);
fail_open() unless defined $today_epoch;

my $script_dir    = dirname(abs_path($0));
my $vault_root    = abs_path("$script_dir/../..");
fail_open() unless defined $vault_root;

my $registry_path = "$vault_root/99 - Sistema/Sync Moodle IED.md";
fail_open() unless -f $registry_path && -r $registry_path;

open my $in_fh, '<:raw', $registry_path or fail_open();
my $raw_md = do { local $/; <$in_fh> };
close $in_fh;
fail_open() unless defined $raw_md;

my $text = decode('UTF-8', $raw_md);
my $line_ending = ($text =~ /\r\n/) ? "\r\n" : "\n";
$text =~ s/\r\n/\n/g;

my @lines = split /\n/, $text, -1;
fail_open() unless @lines && $lines[0] =~ /^---\s*$/;

my $end_idx;
for my $i (1 .. $#lines) {
    if ($lines[$i] =~ /^(?:---|\.\.\.)\s*$/) {
        $end_idx = $i;
        last;
    }
}
fail_open() unless defined $end_idx;

my ($ultimo_sync, $ultimo_promemoria);
my ($sync_line_idx, $promemoria_line_idx);

for my $i (1 .. $end_idx - 1) {
    if ($lines[$i] =~ /^ultimo_sync:\s*["']?(\d{4}-\d{2}-\d{2})["']?\s*$/) {
        $ultimo_sync   = $1;
        $sync_line_idx = $i;
    } elsif ($lines[$i] =~ /^ultimo_promemoria:\s*["']?(\d{4}-\d{2}-\d{2})["']?\s*$/) {
        $ultimo_promemoria   = $1;
        $promemoria_line_idx = $i;
    }
}

my $sync_epoch = parse_ymd_epoch($ultimo_sync);
fail_open() unless defined $sync_epoch;

my $promemoria_epoch = parse_ymd_epoch($ultimo_promemoria);
my $ref_epoch = (defined $promemoria_epoch && $promemoria_epoch > $sync_epoch)
  ? $promemoria_epoch
  : $sync_epoch;

my $days_since_ref = int(($today_epoch - $ref_epoch) / 86400);
fail_open() if $days_since_ref < 7;

if (!$dry_run) {
    if (defined $promemoria_line_idx) {
        $lines[$promemoria_line_idx] = "ultimo_promemoria: $today_str";
    } elsif (defined $sync_line_idx) {
        splice @lines, $sync_line_idx + 1, 0, "ultimo_promemoria: $today_str";
    }
    my $updated = join($line_ending, @lines);
    if (open my $out_fh, '>:raw', $registry_path) {
        print {$out_fh} encode('UTF-8', $updated);
        close $out_fh;
    }
}

my $days_since_sync = int(($today_epoch - $sync_epoch) / 86400);

my $response = {
    injectSteps => [
        {
            systemMessage => {
                systemMessage => "Nota di sistema: all'avvio di questa sessione è già stato mostrato a wasdelo il promemoria settimanale per /sync-moodle (ultimo sync: $ultimo_sync). Non ripeterlo spontaneamente nella risposta; usalo solo come contesto se wasdelo risponde chiedendo di avviare la sincronizzazione.",
                metadata      => {
                    user_markdown => "> 📅 **Promemoria settimanale Moodle IED:** l'ultimo sync risale al **$ultimo_sync** ($days_since_sync giorni fa). Quando vuoi, esegui `/sync-moodle` (oppure `/sync-moodle solo controllo`)."
                }
            }
        }
    ]
};

print $json->encode($response) . "\n";
exit 0;
