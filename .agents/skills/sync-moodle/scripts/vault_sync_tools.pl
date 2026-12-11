#!/usr/bin/env perl
use strict;
use warnings;
use utf8;
use Cwd qw(abs_path getcwd);
use File::Find qw(find);
use File::Basename qw(basename dirname);
use Digest::SHA qw(sha256_hex);
use Encode qw(decode encode);
use Unicode::Normalize qw(NFC);

binmode STDOUT, ':encoding(UTF-8)';
binmode STDERR, ':encoding(UTF-8)';

sub usage {
    print STDERR <<"EOF";
Usage:
  $0 hashes
  $0 check-file <candidate_path>
  $0 pptx-text <file.pptx>
  $0 verify <md_file> [md_file...]
EOF
    exit 2;
}

sub resolve_vault_root {
    my $cwd = abs_path(getcwd());
    return $cwd if defined $cwd && -d "$cwd/99 - Sistema";
    my $script_dir = dirname(abs_path($0));
    my $candidate  = abs_path("$script_dir/../../../..");
    return $candidate if defined $candidate && -d "$candidate/99 - Sistema";
    die "Impossibile individuare la root del Second Brain (manca '99 - Sistema').\n";
}

sub read_bytes {
    my ($path) = @_;
    open my $fh, '<:raw', $path or die "Impossibile aprire '$path': $!\n";
    local $/;
    my $data = <$fh>;
    close $fh;
    return defined $data ? $data : '';
}

sub sha256_file {
    my ($path) = @_;
    open my $fh, '<:raw', $path or die "Impossibile leggere '$path': $!\n";
    my $sha = Digest::SHA->new(256);
    $sha->addfile($fh);
    close $fh;
    return $sha->hexdigest;
}

sub scan_attachments {
    my ($vault_root) = @_;
    my $att_dir = "$vault_root/99 - Sistema/Allegati";
    my @entries;
    my %by_hash;

    if (-d $att_dir) {
        find(
            {
                no_chdir => 1,
                wanted   => sub {
                    my $full = $File::Find::name;
                    my $base = basename($full);
                    if ($base =~ /^\./) {
                        $File::Find::prune = 1 if -d $full;
                        return;
                    }
                    return unless -f $full;

                    my $rel = $full;
                    $rel =~ s{^\Q$vault_root\E/}{};
                    my $rel_nfc = NFC(decode('UTF-8', $rel));
                    my $hex     = sha256_file($full);
                    my $sha12   = substr($hex, 0, 12);

                    my $rec = {
                        full  => $full,
                        rel   => $rel_nfc,
                        hex   => $hex,
                        sha12 => $sha12,
                    };
                    push @entries, $rec;
                    push @{ $by_hash{$hex} }, $rec;
                },
            },
            $att_dir
        );
    }

    @entries = sort { $a->{rel} cmp $b->{rel} } @entries;

    my @duplicates;
    for my $hex (sort keys %by_hash) {
        if (@{ $by_hash{$hex} } > 1) {
            push @duplicates, $by_hash{$hex};
        }
    }

    return {
        entries          => \@entries,
        by_hash          => \%by_hash,
        attachments_count => scalar(@entries),
        unique_hashes     => scalar(keys %by_hash),
        duplicates        => \@duplicates,
        duplicate_count   => scalar(@duplicates),
    };
}

sub cmd_hashes {
    my ($vault_root) = @_;
    my $scan = scan_attachments($vault_root);

    for my $rec (@{ $scan->{entries} }) {
        print "$rec->{sha12}\t$rec->{rel}\n";
    }
    print "Attachments count: $scan->{attachments_count}\n";
    print "Unique SHA-256 hashes: $scan->{unique_hashes}\n";
    print "Duplicate hashes: $scan->{duplicate_count}\n";

    if ($scan->{duplicate_count} > 0) {
        for my $group (@{ $scan->{duplicates} }) {
            my $sha12 = $group->[0]{sha12};
            my $paths = join(', ', map { $_->{rel} } @$group);
            print "DUPLICATE GROUP\t$sha12\t$paths\n";
        }
        exit 1;
    }
    exit 0;
}

sub cmd_check_file {
    my ($vault_root, $candidate) = @_;
    usage() unless defined $candidate && length $candidate;
    if (!-f $candidate || !-r $candidate) {
        print STDERR "File non trovato o non leggibile: $candidate\n";
        exit 2;
    }

    my $hex   = sha256_file($candidate);
    my $sha12 = substr($hex, 0, 12);
    my $scan  = scan_attachments($vault_root);

    if (exists $scan->{by_hash}{$hex}) {
        my $existing = $scan->{by_hash}{$hex}[0]{rel};
        print "DUPLICATE\t$sha12\t$existing\n";
    } else {
        my $cand_nfc = NFC(decode('UTF-8', $candidate));
        print "NEW\t$sha12\t$cand_nfc\n";
    }
    exit 0;
}

sub decode_xml_entities {
    my ($text) = @_;
    return '' unless defined $text;
    $text =~ s/&#x([0-9a-fA-F]+);/chr(hex($1))/ge;
    $text =~ s/&#([0-9]+);/chr($1)/ge;
    $text =~ s/&lt;/</g;
    $text =~ s/&gt;/>/g;
    $text =~ s/&quot;/"/g;
    $text =~ s/&apos;/'/g;
    $text =~ s/&amp;/&/g;
    return $text;
}

sub list_zip_entries {
    my ($pptx) = @_;
    my @entries;

    if (open my $fh, '-|', 'unzip', '-Z1', $pptx) {
        binmode $fh, ':raw';
        while (my $line = <$fh>) {
            $line =~ s/[\r\n]+$//;
            push @entries, decode('UTF-8', $line) if length $line;
        }
        close $fh;
        return @entries if $? == 0 && @entries;
    }

    @entries = ();
    open my $lfh, '-|', 'unzip', '-l', $pptx or die "Impossibile eseguire unzip su '$pptx': $!\n";
    binmode $lfh, ':raw';
    while (my $line = <$lfh>) {
        $line =~ s/[\r\n]+$//;
        if ($line =~ /^\s*\d+\s+\d{2,4}-\d{2}-\d{2,4}\s+\d{2}:\d{2}\s+(.+)$/) {
            push @entries, decode('UTF-8', $1);
        }
    }
    close $lfh;
    die "Impossibile leggere il contenuto ZIP di '$pptx'.\n" if $? != 0;
    return @entries;
}

sub read_zip_entry_utf8 {
    my ($pptx, $entry) = @_;
    open my $fh, '-|', 'unzip', '-p', $pptx, $entry
      or die "Impossibile estrarre '$entry' da '$pptx': $!\n";
    binmode $fh, ':raw';
    local $/;
    my $raw = <$fh>;
    close $fh;
    return '' unless defined $raw;
    return decode('UTF-8', $raw);
}

sub cmd_pptx_text {
    my ($pptx) = @_;
    usage() unless defined $pptx && length $pptx;
    if (!-f $pptx || !-r $pptx) {
        print STDERR "File PPTX non trovato o non leggibile: $pptx\n";
        exit 2;
    }

    my @entries = list_zip_entries($pptx);
    my %entry_set = map { $_ => 1 } @entries;

    my @slides;
    for my $e (@entries) {
        if ($e =~ m{^ppt/slides/slide(\d+)\.xml$}) {
            push @slides, { num => int($1), entry => $e };
        }
    }
    @slides = sort { $a->{num} <=> $b->{num} } @slides;

    for my $s (@slides) {
        my $num = $s->{num};
        my $xml = read_zip_entry_utf8($pptx, $s->{entry});
        my @paragraphs;

        while ($xml =~ m{<a:p\b[^>]*>(.*?)</a:p>}gs) {
            my $p_xml = $1;
            my $p_text = '';
            while ($p_xml =~ m{<a:t(?:\s[^>]*)?>(.*?)</a:t>}gs) {
                $p_text .= decode_xml_entities($1);
            }
            $p_text =~ s/^\s+|\s+$//g;
            push @paragraphs, $p_text if $p_text =~ /\S/;
        }

        my @links;
        my %seen_links;
        my $rels_entry = "ppt/slides/_rels/slide$num.xml.rels";
        if ($entry_set{$rels_entry}) {
            my $rels_xml = read_zip_entry_utf8($pptx, $rels_entry);
            while ($rels_xml =~ m{Target\s*=\s*(?:"(https?://[^"]+)"|'(https?://[^']+)')}gsi) {
                my $url = decode_xml_entities(defined $1 ? $1 : $2);
                next if $seen_links{$url}++;
                push @links, $url;
            }
        }

        print "=== Slide $num ===\n";
        for my $p (@paragraphs) {
            print "$p\n";
        }
        if (@links) {
            print "Links:\n";
            for my $url (@links) {
                print "- $url\n";
            }
        }
        print "\n";
    }
    exit 0;
}

sub build_valid_targets {
    my ($vault_root) = @_;
    my %targets;

    find(
        {
            no_chdir => 1,
            wanted   => sub {
                my $full = $File::Find::name;
                my $base = basename($full);
                if ($base =~ /^\./) {
                    $File::Find::prune = 1 if -d $full;
                    return;
                }
                return unless -f $full;

                my $rel = $full;
                $rel =~ s{^\Q$vault_root\E/}{};
                my $rel_nfc  = NFC(decode('UTF-8', $rel));
                my $base_nfc = NFC(decode('UTF-8', $base));

                if ($base_nfc =~ /\.md$/i) {
                    my $base_no_ext = $base_nfc;
                    $base_no_ext =~ s/\.md$//i;
                    my $rel_no_ext = $rel_nfc;
                    $rel_no_ext =~ s/\.md$//i;
                    $targets{$base_no_ext} = 1;
                    $targets{$rel_no_ext}  = 1;
                    $targets{$rel_nfc}     = 1;
                } else {
                    $targets{$base_nfc} = 1;
                    $targets{$rel_nfc}  = 1;
                }
            },
        },
        $vault_root
    );

    return \%targets;
}

sub validate_frontmatter {
    my ($text) = @_;
    my @lines = split /\n/, $text, -1;
    return 'Frontmatter YAML mancante alla riga 1' unless @lines && $lines[0] =~ /^---\s*$/;

    my $end_idx;
    for my $i (1 .. $#lines) {
        if ($lines[$i] =~ /^(?:---|\.\.\.)\s*$/) {
            $end_idx = $i;
            last;
        }
    }
    return 'Frontmatter YAML non chiuso (manca --- finale)' unless defined $end_idx;

    for my $i (1 .. $end_idx - 1) {
        my $line = $lines[$i];
        next if $line =~ /^\s*$/;
        next if $line =~ /^\s*#/;
        next if $line =~ /^\s+/;       # chiavi annidate, liste indentate o continuazioni
        next if $line =~ /^-\s*/;      # item lista a livello 0
        next if $line =~ /^[A-Za-z0-9_.-]+(?:\s+[A-Za-z0-9_.-]+)*\s*:/;
        return "Riga YAML non valida alla riga " . ($i + 1) . ": $line";
    }
    return undef;
}

sub strip_code {
    my ($text) = @_;
    my @out;
    my $in_fence = 0;
    for my $line (split /\n/, $text, -1) {
        if ($line =~ /^\s*```/) {
            $in_fence = !$in_fence;
            next;
        }
        next if $in_fence;
        $line =~ s/`[^`\n]*`//g;
        push @out, $line;
    }
    return join "\n", @out;
}

sub cmd_verify {
    my ($vault_root, @files) = @_;
    usage() unless @files;

    my $scan    = scan_attachments($vault_root);
    my $targets = build_valid_targets($vault_root);

    my @yaml_errors;
    my @broken_links;
    my $checked = 0;

    for my $arg (@files) {
        my $path = -f $arg ? $arg : "$vault_root/$arg";
        my $display = NFC(decode('UTF-8', $arg));
        $checked++;

        if (!-f $path || !-r $path) {
            push @yaml_errors, "$display: file non trovato o non leggibile";
            next;
        }

        my $raw = read_bytes($path);
        my $text = decode('UTF-8', $raw);
        $text =~ s/^\x{FEFF}//;
        $text =~ s/\r\n/\n/g;

        if (my $yaml_err = validate_frontmatter($text)) {
            push @yaml_errors, "$display: $yaml_err";
        }

        my $clean = strip_code($text);
        while ($clean =~ /!?\[\[([^\[\]\n]+)\]\]/g) {
            my $raw_link = $1;
            my $target   = $raw_link;
            $target =~ s/\|.*$//;
            $target =~ s/#.*$//;
            $target =~ s/^\s+|\s+$//g;
            next if $target eq '';

            my $norm = NFC($target);
            if (!exists $targets->{$norm}) {
                push @broken_links, "$display -> [[$raw_link]] (target: '$norm')";
            }
        }
    }

    my $yaml_err_count   = scalar(@yaml_errors);
    my $broken_count     = scalar(@broken_links);
    my $duplicate_count  = $scan->{duplicate_count};

    print "Attachments count: $scan->{attachments_count}\n";
    print "Unique SHA-256 hashes: $scan->{unique_hashes}\n";
    print "Duplicate hashes: $duplicate_count\n";
    print "Checked markdown files: $checked\n";
    print "YAML errors: $yaml_err_count\n";
    print "Broken wikilinks: $broken_count\n";

    if ($duplicate_count > 0) {
        for my $group (@{ $scan->{duplicates} }) {
            my $sha12 = $group->[0]{sha12};
            my $paths = join(', ', map { $_->{rel} } @$group);
            print "DUPLICATE\t$sha12\t$paths\n";
        }
    }
    for my $err (@yaml_errors) {
        print "YAML ERROR: $err\n";
    }
    for my $brk (@broken_links) {
        print "BROKEN WIKILINK: $brk\n";
    }

    exit(($duplicate_count == 0 && $yaml_err_count == 0 && $broken_count == 0) ? 0 : 1);
}

my $cmd = shift @ARGV;
usage() unless defined $cmd;

my $vault_root = resolve_vault_root();

if ($cmd eq 'hashes') {
    cmd_hashes($vault_root);
} elsif ($cmd eq 'check-file') {
    cmd_check_file($vault_root, @ARGV);
} elsif ($cmd eq 'pptx-text') {
    cmd_pptx_text(@ARGV);
} elsif ($cmd eq 'verify') {
    cmd_verify($vault_root, @ARGV);
} else {
    usage();
}
